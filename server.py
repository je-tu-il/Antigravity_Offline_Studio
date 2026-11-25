#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity Offline Studio - Serveur Local
Permet de visualiser, gérer, filtrer par projet, renommer, épingler et supprimer vos conversations Antigravity hors-ligne.
100% autonome, zéro dépendance externe (Python 3 standard).
"""

import os
import sys
import json
import re
import time
import shutil
import subprocess
import webbrowser
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from datetime import datetime
from collections import Counter

DEFAULT_PORT = 8765
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
BRAIN_DIR = Path(os.environ.get("USERPROFILE", "C:/Users/JulesR")) / ".gemini" / "antigravity" / "brain"
TRASH_DIR = BRAIN_DIR / ".trash"
META_FILE = BASE_DIR / "conversations_meta.json"

PATH_PATTERN = re.compile(r'([A-Za-z]:[\\/](?:(?!&&|\|\|)[^\"\'\n\r<>`()\[\]|;,:])+)')

CONTAINER_DIRS = {
    "PROJET_PERSO",
    "PROJETS",
    "01_APPLICATIONS_DESKTOP",
    "02_APPLICATIONS_MOBILES",
    "03_SCRIPTS",
    "04_PROJETS_ENTREPRISE_ET_3D",
    "05_PROJETS_WEB",
    "06_IA_ET_AUTOMATION",
    "07_PORTFOLIO_ET_DOCS",
    "08_ARCHIVES_ET_DIVERS",
}

ARTIFACT_EXTS = {".md", ".json", ".txt", ".py", ".js", ".html", ".css", ".bat"}

# Cache mémoire pour éviter de re-scanner les fichiers à chaque requête
PROJECT_CACHE = {}

def load_metadata():
    if META_FILE.exists():
        try:
            with open(META_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"custom_titles": {}, "custom_projects": {}, "pinned": []}

def save_metadata(meta):
    try:
        with open(META_FILE, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Erreur sauvegarde métadonnées: {e}")

def _iter_decoded_texts(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _iter_decoded_texts(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _iter_decoded_texts(item)

def _strip_outer_delimiters(text):
    cleaned = text
    while cleaned:
        prev = cleaned
        cleaned = cleaned.strip(" \t\"`.,;:")
        if len(cleaned) >= 2 and cleaned.startswith("'") and cleaned.endswith("'"):
            cleaned = cleaned[1:-1]
        for open_ch, close_ch in (("(", ")"), ("[", "]"), ("{", "}")):
            if cleaned.endswith(close_ch) and cleaned.count(close_ch) > cleaned.count(open_ch):
                cleaned = cleaned[:-1]
            if cleaned.startswith(open_ch) and cleaned.count(open_ch) > cleaned.count(close_ch):
                cleaned = cleaned[1:]
        if cleaned == prev:
            break
    return cleaned

def _unescape_raw_json_fallback(raw_line):
    escape_map = {"\\": "\\", "n": "\n", "r": "\r", "t": "\t", '"': '"', "/": "/"}
    return re.sub(r'\\(\\|n|r|t|"|/)', lambda m: escape_map[m.group(1)], raw_line)

def _clean_extracted_path(raw_path):
    if not raw_path:
        return ""
    cleaned = re.split(r"\r?\n", raw_path)[0]
    if re.match(r"^[A-Za-z]:\\\\", cleaned):
        cleaned = re.split(r"(?<!\\)(?:\\\\)*\\[nrt]", cleaned)[0]
    cleaned = re.split(r"\s*(?:&&|\|\||[|;])\s*", cleaned)[0]
    cleaned = cleaned.replace("\\\\", "/").replace("\\", "/")
    cleaned = re.sub(r"/+", "/", cleaned)
    cleaned = _strip_outer_delimiters(cleaned)
    cleaned = cleaned.rstrip("/")
    if not cleaned or re.match(r"^[A-Za-z]:/?$", cleaned):
        return ""
    return cleaned

def _clean_project_candidate(name):
    if not name:
        return ""
    cleaned = _strip_outer_delimiters(name)
    if not cleaned or len(cleaned) <= 1 or ":" in cleaned or cleaned in {".", ".."}:
        return ""
    if "\n" in cleaned or "\r" in cleaned or "\\n" in cleaned:
        return ""
    return cleaned

def _extract_user_request(text):
    if not text:
        return ""
    if "<USER_REQUEST>" in text and "</USER_REQUEST>" in text:
        return text.split("<USER_REQUEST>", 1)[1].split("</USER_REQUEST>", 1)[0].strip()
    return text.strip()

def _clean_system_message(text):
    if not text:
        return ""
    cleaned = text.strip()
    preamble = (
        "The following is a <SYSTEM_MESSAGE> not actually sent by the user. "
        "It is provided by the system as important information to pay attention to."
    )
    if preamble in cleaned:
        cleaned = cleaned.split(preamble, 1)[1].strip()
    if "<SYSTEM_MESSAGE>" in cleaned:
        after = cleaned.rsplit("<SYSTEM_MESSAGE>", 1)[1]
        if "</SYSTEM_MESSAGE>" in after:
            after = after.split("</SYSTEM_MESSAGE>", 1)[0]
        cleaned = after.strip()
    m_msg = re.match(r"^\[Message\]\s+.*?\bcontent=(.*)$", cleaned, flags=re.DOTALL)
    if m_msg:
        cleaned = m_msg.group(1).strip()
    return cleaned

def _extract_artifact_summary(folder):
    preferred_names = ["task.md", "implementation_plan.md", "walkthrough.md"]
    candidate_files = []
    for name in preferred_names:
        p = folder / name
        if p.is_file():
            candidate_files.append(p)
    try:
        for f in sorted(folder.iterdir(), key=lambda x: x.name.lower()):
            if f.is_file() and not f.name.endswith(".metadata.json") and f.suffix.lower() in ARTIFACT_EXTS:
                if f not in candidate_files:
                    candidate_files.append(f)
        for sub_name in ("scratch", ".user_uploaded"):
            sub_dir = folder / sub_name
            if sub_dir.is_dir():
                for sub in sorted(sub_dir.glob("**/*"), key=lambda x: str(x).lower()):
                    if sub.is_file() and not sub.name.endswith(".metadata.json") and sub.suffix.lower() in ARTIFACT_EXTS:
                        candidate_files.append(sub)
    except Exception:
        pass

    for fpath in candidate_files:
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                snippet = f.read(2048)
            lines = [ln.strip() for ln in snippet.splitlines() if ln.strip()]
            if not lines:
                continue
            first_line = lines[0].lstrip("#").strip() if lines[0].startswith("#") else lines[0]
            rest = " ".join(lines[1:4])
            combined = f"{first_line} - {rest}".strip(" -") if (first_line and rest and len(first_line) < 60) else (first_line or rest)
            if combined:
                return combined
        except Exception:
            continue
    return ""

def _summarize_steps_and_folder(folder, steps):
    first_user_prompt = ""
    first_planner = ""
    first_planner_thinking = ""
    first_system = ""
    first_generic = ""
    created_at = None

    for entry in steps:
        if not isinstance(entry, dict):
            continue
        stype = entry.get("type")
        content = entry.get("content") or ""
        thinking = entry.get("thinking") or ""

        if stype == "USER_INPUT" and not first_user_prompt:
            extracted = _extract_user_request(content)
            if extracted:
                first_user_prompt = extracted
                if not created_at:
                    created_at = entry.get("created_at")
                break
        elif stype == "PLANNER_RESPONSE":
            if content.strip() and not first_planner:
                first_planner = content.strip()
                if not created_at:
                    created_at = entry.get("created_at")
            elif thinking.strip() and not first_planner_thinking:
                first_planner_thinking = thinking.strip()
                if not created_at:
                    created_at = entry.get("created_at")
        elif stype == "SYSTEM_MESSAGE" and not first_system:
            cleaned = _clean_system_message(content)
            if cleaned:
                first_system = cleaned
                if not created_at:
                    created_at = entry.get("created_at")
        elif stype == "GENERIC" and not first_generic:
            if content.strip():
                first_generic = content.strip()
                if not created_at:
                    created_at = entry.get("created_at")

    summary_text = (
        first_user_prompt
        or first_planner
        or first_system
        or first_planner_thinking
        or first_generic
        or _extract_artifact_summary(folder)
    )
    normalized = re.sub(r"\s+", " ", summary_text).strip() if summary_text else ""
    auto_title = normalized[:90].strip() if normalized else f"Session {folder.name[:8]}"
    if not auto_title:
        auto_title = f"Session {folder.name[:8]}"
    prompt_preview = normalized[:250]
    return auto_title, prompt_preview, created_at

def detect_project_for_folder(folder_path):
    folder_name = folder_path.name
    if folder_name in PROJECT_CACHE:
        return PROJECT_CACHE[folder_name]

    log_full = folder_path / ".system_generated" / "logs" / "transcript_full.jsonl"
    log_compact = folder_path / ".system_generated" / "logs" / "transcript.jsonl"
    log_file = log_compact if log_compact.exists() else (log_full if log_full.exists() else None)

    cand_projects = []

    if log_file:
        try:
            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f):
                    if i > 40:
                        break
                    raw_line = line.strip()
                    if not raw_line:
                        continue
                    try:
                        parsed = json.loads(raw_line)
                        texts = list(_iter_decoded_texts(parsed))
                    except json.JSONDecodeError:
                        texts = [_unescape_raw_json_fallback(raw_line)]
                    except Exception:
                        texts = [_unescape_raw_json_fallback(raw_line)]

                    for text in texts:
                        if not text:
                            continue

                        # Workspaces et Command Working Directory
                        if "Active Workspaces:" in text:
                            for m_ws in re.finditer(r"Active Workspaces:[ \t]*\r?\n((?:[ \t]*-[ \t]*[^\r\n]+(?:\r?\n|$))+)", text):
                                for ws_line in m_ws.group(1).splitlines():
                                    m_item = re.match(r"^[ \t]*-[ \t]*(.+)$", ws_line)
                                    if not m_item:
                                        continue
                                    clean_ws = _clean_extracted_path(m_item.group(1))
                                    if clean_ws:
                                        cand = _clean_project_candidate(Path(clean_ws).name)
                                        if cand:
                                            cand_projects.append(cand)

                        if "Command Working Directory:" in text:
                            for m_cwd in re.finditer(r"Command Working Directory:\s*([^\r\n]+)", text):
                                clean_cwd = _clean_extracted_path(m_cwd.group(1))
                                if clean_cwd:
                                    cand = _clean_project_candidate(Path(clean_cwd).name)
                                    if cand:
                                        cand_projects.append(cand)

                        # Recherche de chemins de projets dans les commandes / arguments
                        matches = PATH_PATTERN.findall(text)
                        for m in matches:
                            norm = _clean_extracted_path(m)
                            if not norm:
                                continue
                            if ".gemini" in norm or "AppData" in norm or "Temp" in norm:
                                continue
                            parts = [p for p in norm.split("/") if p and ":" not in p]
                            for idx, p in enumerate(parts):
                                if p.upper() in CONTAINER_DIRS and idx + 1 < len(parts):
                                    nxt = parts[idx + 1]
                                    if nxt.upper() in CONTAINER_DIRS and idx + 2 < len(parts):
                                        continue
                                    cand = _clean_project_candidate(nxt)
                                    if cand:
                                        cand_projects.append(cand)
                                elif idx > 0 and parts[idx - 1].upper() in ["RESTE", "DEV", "WORKSPACE", "PROJECTS"]:
                                    p_upper = p.upper()
                                    matched_container = next((c for c in CONTAINER_DIRS if p_upper.startswith(c + " ")), None)
                                    cand = matched_container if matched_container else _clean_project_candidate(p)
                                    if cand:
                                        cand_projects.append(cand)
                                elif p.lower() in ["ia_local", "spyklavier", "musictinder", "offlineminecraftserv", "synctrain_offlinemusic", "starterplayer"]:
                                    cand = _clean_project_candidate(p)
                                    if cand:
                                        cand_projects.append(cand)
        except Exception:
            pass

    if cand_projects:
        specific_projects = [c for c in cand_projects if c.upper() not in CONTAINER_DIRS]
        pool = specific_projects if specific_projects else cand_projects
        project_name = Counter(pool).most_common(1)[0][0]
    else:
        project_name = "Général / Sans projet"

    PROJECT_CACHE[folder_name] = project_name
    return project_name


class AntigravityViewerHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(STATIC_DIR), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/api/conversations":
            self.handle_list_conversations(query)
        elif path.startswith("/api/conversation/"):
            conv_id = path.split("/api/conversation/")[1].strip()
            self.handle_get_conversation(conv_id, query)
        elif path == "/api/artifact":
            self.handle_get_artifact(query)
        elif path == "/api/status":
            self.handle_status()
        elif path.startswith("/api/export/"):
            conv_id = path.split("/api/export/")[1].strip()
            self.handle_export(conv_id, query)
        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"
        
        try:
            data = json.loads(body) if body else {}
        except Exception:
            data = {}

        if path == "/api/open-folder":
            self.handle_open_folder(data)
        elif path == "/api/conversations/rename":
            self.handle_rename(data)
        elif path == "/api/conversations/set-project":
            self.handle_set_project(data)
        elif path == "/api/conversations/pin":
            self.handle_pin(data)
        elif path == "/api/conversations/delete":
            self.handle_delete(data)
        elif path == "/api/conversations/restore":
            self.handle_restore(data)
        elif path == "/api/conversations/empty-trash":
            self.handle_empty_trash()
        else:
            self.send_json_response({"error": "Route inconnue"}, status=404)

    def send_json_response(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def handle_status(self):
        self.send_json_response({
            "status": "online",
            "brain_dir": str(BRAIN_DIR),
            "trash_dir": str(TRASH_DIR),
            "exists": BRAIN_DIR.exists()
        })

    def handle_list_conversations(self, query):
        if not BRAIN_DIR.exists():
            self.send_json_response({"error": "Brain dir not found", "items": [], "projects": []})
            return

        search_filter = query.get("q", [""])[0].strip().lower()
        view_trash = query.get("trash", ["0"])[0] == "1"
        project_filter = query.get("project", [""])[0].strip()

        meta = load_metadata()
        custom_titles = meta.get("custom_titles", {})
        custom_projects = meta.get("custom_projects", {})
        pinned_list = set(meta.get("pinned", []))

        target_root = TRASH_DIR if view_trash else BRAIN_DIR
        convs = []
        all_projects_counter = Counter()

        if target_root.exists():
            for folder in target_root.iterdir():
                if not folder.is_dir():
                    continue
                if folder.name.startswith(".") and not view_trash:
                    continue

                log_full = folder / ".system_generated" / "logs" / "transcript_full.jsonl"
                log_compact = folder / ".system_generated" / "logs" / "transcript.jsonl"
                log_file = log_compact if log_compact.exists() else (log_full if log_full.exists() else None)

                step_count = 0
                has_artifacts = False
                steps = []

                if log_file:
                    try:
                        with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                            for line in f:
                                stripped = line.strip()
                                if not stripped:
                                    continue
                                step_count += 1
                                try:
                                    entry = json.loads(stripped)
                                    steps.append(entry)
                                except Exception:
                                    pass
                    except Exception:
                        pass

                try:
                    for f in folder.iterdir():
                        if f.is_file() and not f.name.endswith(".metadata.json") and f.suffix.lower() in ARTIFACT_EXTS:
                            has_artifacts = True
                            break
                        elif f.is_dir() and f.name in ("scratch", ".user_uploaded"):
                            for sub in f.glob("**/*"):
                                if sub.is_file() and not sub.name.endswith(".metadata.json") and sub.suffix.lower() in ARTIFACT_EXTS:
                                    has_artifacts = True
                                    break
                            if has_artifacts:
                                break
                except Exception:
                    pass

                # Ignorer les dossiers utilitaires vides (aucun log exploitable et aucun artefact)
                if (not log_file or step_count == 0) and not has_artifacts:
                    continue

                auto_title, prompt_preview, created_at = _summarize_steps_and_folder(folder, steps)
                stat = folder.stat()

                mtime = stat.st_mtime
                dt = datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M:%S")

                # Détermination du projet
                detected_project = detect_project_for_folder(folder)
                project = custom_projects.get(folder.name, detected_project)
                all_projects_counter[project] += 1

                is_pinned = folder.name in pinned_list
                custom_title = custom_titles.get(folder.name, "")

                # Le titre affiché est distinct de la catégorie projet
                display_title = custom_title if custom_title else auto_title

                item = {
                    "id": folder.name,
                    "title": display_title,
                    "auto_title": auto_title,
                    "custom_title": custom_title,
                    "project": project,
                    "prompt_preview": prompt_preview,
                    "mtime": mtime,
                    "date_formatted": dt,
                    "created_at": created_at,
                    "step_count": step_count,
                    "has_artifacts": has_artifacts,
                    "is_pinned": is_pinned,
                    "is_trash": view_trash,
                    "path": str(folder)
                }

                # Filtre par projet
                if project_filter and project != project_filter:
                    continue

                # Filtre par recherche
                if search_filter:
                    combined_text = f"{folder.name} {display_title} {auto_title} {custom_title} {project} {prompt_preview}".lower()
                    if search_filter not in combined_text:
                        continue

                convs.append(item)

        # Trier : d'abord les épinglés, puis par date descendante
        convs.sort(key=lambda x: (not x["is_pinned"], -x["mtime"]))

        trash_count = 0
        if TRASH_DIR.exists():
            trash_count = len([d for d in TRASH_DIR.iterdir() if d.is_dir()])

        # Projets triés par occurrence
        projects_list = [{"name": p, "count": c} for p, c in all_projects_counter.most_common()]

        self.send_json_response({
            "items": convs,
            "total": len(convs),
            "projects": projects_list,
            "trash_count": trash_count
        })

    def handle_get_conversation(self, conv_id, query):
        in_trash = query.get("trash", ["0"])[0] == "1"
        conv_dir = (TRASH_DIR if in_trash else BRAIN_DIR) / conv_id

        if not conv_dir.exists() or not conv_dir.is_dir():
            self.send_json_response({"error": "Conversation non trouvée"}, status=404)
            return

        log_full = conv_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
        log_compact = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
        log_file = log_full if log_full.exists() else (log_compact if log_compact.exists() else None)

        raw_steps = []
        tokens_stats = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0}

        if log_file:
            try:
                with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            try:
                                d = json.loads(line)
                                raw_steps.append(d)
                                tokens_stats["input_tokens"] += d.get("input_tokens", 0)
                                tokens_stats["output_tokens"] += d.get("output_tokens", 0)
                                tokens_stats["cache_read_tokens"] += d.get("cache_read_tokens", 0)
                            except Exception:
                                pass
            except Exception:
                pass

        turns = []
        current_turn = None

        for step in raw_steps:
            stype = step.get("type")
            source = step.get("source")
            content = step.get("content", "")
            thinking = step.get("thinking", "")
            tool_calls = step.get("tool_calls", [])
            created_at = step.get("created_at", "")
            step_idx = step.get("step_index", 0)

            if stype == "USER_INPUT":
                display_content = content
                if "<USER_REQUEST>" in content:
                    parts = content.split("<USER_REQUEST>")
                    req_part = parts[1].split("</USER_REQUEST>")[0].strip()
                    display_content = req_part

                current_turn = {
                    "id": f"turn_{step_idx}",
                    "created_at": created_at,
                    "user_message": {
                        "text": display_content,
                        "raw": content,
                        "created_at": created_at
                    },
                    "assistant_responses": [],
                    "intermediate_steps": []
                }
                turns.append(current_turn)

            elif stype == "SYSTEM_MESSAGE":
                if current_turn is None:
                    current_turn = {
                        "id": f"turn_{step_idx}",
                        "created_at": created_at,
                        "user_message": None,
                        "system_message": content,
                        "assistant_responses": [],
                        "intermediate_steps": []
                    }
                    turns.append(current_turn)
                else:
                    current_turn["intermediate_steps"].append({
                        "type": "system",
                        "content": content,
                        "created_at": created_at
                    })

            elif stype == "PLANNER_RESPONSE":
                if current_turn is None:
                    current_turn = {
                        "id": f"turn_{step_idx}",
                        "created_at": created_at,
                        "user_message": None,
                        "assistant_responses": [],
                        "intermediate_steps": []
                    }
                    turns.append(current_turn)

                if content and not tool_calls:
                    current_turn["assistant_responses"].append({
                        "step_index": step_idx,
                        "text": content,
                        "thinking": thinking,
                        "created_at": created_at
                    })
                else:
                    current_turn["intermediate_steps"].append({
                        "type": "model_action",
                        "step_index": step_idx,
                        "thinking": thinking,
                        "tool_calls": tool_calls,
                        "created_at": created_at
                    })

            elif stype == "GENERIC":
                if current_turn is not None and current_turn["intermediate_steps"]:
                    last_step = current_turn["intermediate_steps"][-1]
                    if last_step.get("type") == "model_action":
                        last_step["tool_output"] = content
                    else:
                        current_turn["intermediate_steps"].append({
                            "type": "tool_output",
                            "step_index": step_idx,
                            "output": content,
                            "created_at": created_at
                        })
                elif current_turn is not None:
                    current_turn["intermediate_steps"].append({
                        "type": "tool_output",
                        "step_index": step_idx,
                        "output": content,
                        "created_at": created_at
                    })

            elif stype == "ERROR_MESSAGE":
                if current_turn is not None:
                    current_turn["intermediate_steps"].append({
                        "type": "error",
                        "step_index": step_idx,
                        "content": content,
                        "created_at": created_at
                    })

        artifacts = []
        try:
            for item in conv_dir.iterdir():
                if item.is_file():
                    if item.name.endswith(".metadata.json"):
                        continue
                    ext = item.suffix.lower()
                    if ext in [".md", ".json", ".txt", ".py", ".js", ".html", ".css", ".bat"]:
                        artifacts.append({
                            "name": item.name,
                            "size": item.stat().st_size,
                            "ext": ext,
                            "relative_path": item.name
                        })
                elif item.is_dir() and item.name in ["scratch", ".user_uploaded"]:
                    for sub in item.glob("**/*"):
                        if sub.is_file():
                            if sub.name.endswith(".metadata.json"):
                                continue
                            artifacts.append({
                                "name": f"{item.name}/{sub.name}",
                                "size": sub.stat().st_size,
                                "ext": sub.suffix.lower(),
                                "relative_path": str(sub.relative_to(conv_dir)).replace("\\", "/")
                            })
        except Exception:
            pass

        meta = load_metadata()
        custom_title = meta.get("custom_titles", {}).get(conv_id, "")
        custom_project = meta.get("custom_projects", {}).get(conv_id, "")
        is_pinned = conv_id in meta.get("pinned", [])
        project = custom_project if custom_project else detect_project_for_folder(conv_dir)

        auto_title, prompt_preview, _ = _summarize_steps_and_folder(conv_dir, raw_steps)
        display_title = custom_title if custom_title else auto_title

        self.send_json_response({
            "id": conv_id,
            "title": display_title,
            "auto_title": auto_title,
            "custom_title": custom_title,
            "prompt_preview": prompt_preview,
            "project": project,
            "is_pinned": is_pinned,
            "is_trash": in_trash,
            "turns": turns,
            "tokens_stats": tokens_stats,
            "raw_steps_count": len(raw_steps),
            "artifacts": artifacts,
            "dir_path": str(conv_dir)
        })

    def handle_get_artifact(self, query):
        conv_id = query.get("id", [""])[0].strip()
        rel_path = query.get("file", [""])[0].strip()
        in_trash = query.get("trash", ["0"])[0] == "1"

        if not conv_id or not rel_path or ".." in rel_path or rel_path.startswith("/") or rel_path.startswith("\\"):
            self.send_json_response({"error": "Requête invalide"}, status=400)
            return

        file_path = (TRASH_DIR if in_trash else BRAIN_DIR) / conv_id / rel_path
        if not file_path.exists() or not file_path.is_file():
            self.send_json_response({"error": "Fichier introuvable"}, status=404)
            return

        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            self.send_json_response({
                "filename": file_path.name,
                "content": content,
                "size": file_path.stat().st_size
            })
        except Exception as e:
            self.send_json_response({"error": str(e)}, status=500)

    def handle_open_folder(self, data):
        conv_id = data.get("id", "").strip()
        in_trash = data.get("trash", False)
        target_dir = (TRASH_DIR if in_trash else BRAIN_DIR) / conv_id
        if target_dir.exists() and target_dir.is_dir():
            if sys.platform == "win32":
                os.startfile(str(target_dir))
            self.send_json_response({"success": True, "path": str(target_dir)})
        else:
            self.send_json_response({"error": "Dossier introuvable"}, status=404)

    def handle_rename(self, data):
        conv_id = data.get("id", "").strip()
        new_title = data.get("title", "").strip()
        if not conv_id:
            self.send_json_response({"error": "ID manquant"}, status=400)
            return

        meta = load_metadata()
        if new_title:
            meta["custom_titles"][conv_id] = new_title
        else:
            meta["custom_titles"].pop(conv_id, None)
        save_metadata(meta)
        self.send_json_response({"success": True, "title": new_title})

    def handle_set_project(self, data):
        conv_id = data.get("id", "").strip()
        new_project = data.get("project", "").strip()
        if not conv_id:
            self.send_json_response({"error": "ID manquant"}, status=400)
            return

        meta = load_metadata()
        if "custom_projects" not in meta:
            meta["custom_projects"] = {}
        if new_project:
            meta["custom_projects"][conv_id] = new_project
        else:
            meta["custom_projects"].pop(conv_id, None)
        save_metadata(meta)
        PROJECT_CACHE[conv_id] = new_project
        self.send_json_response({"success": True, "project": new_project})

    def handle_pin(self, data):
        conv_id = data.get("id", "").strip()
        if not conv_id:
            self.send_json_response({"error": "ID manquant"}, status=400)
            return

        meta = load_metadata()
        pinned = meta.get("pinned", [])
        if conv_id in pinned:
            pinned.remove(conv_id)
            is_pinned = False
        else:
            pinned.append(conv_id)
            is_pinned = True
        meta["pinned"] = pinned
        save_metadata(meta)
        self.send_json_response({"success": True, "is_pinned": is_pinned})

    def handle_delete(self, data):
        ids = data.get("ids", [])
        conv_id = data.get("id", "").strip()
        if conv_id and conv_id not in ids:
            ids.append(conv_id)

        permanent = data.get("permanent", False)
        in_trash = data.get("trash", False)

        deleted_count = 0
        TRASH_DIR.mkdir(parents=True, exist_ok=True)

        for cid in ids:
            src_dir = (TRASH_DIR if in_trash else BRAIN_DIR) / cid
            if not src_dir.exists() or not src_dir.is_dir():
                continue

            try:
                if permanent or in_trash:
                    shutil.rmtree(src_dir)
                    PROJECT_CACHE.pop(cid, None)
                    deleted_count += 1
                else:
                    dest_dir = TRASH_DIR / cid
                    if dest_dir.exists():
                        shutil.rmtree(dest_dir)
                    shutil.move(str(src_dir), str(dest_dir))
                    deleted_count += 1
            except Exception as e:
                print(f"Erreur suppression {cid}: {e}")

        if permanent or in_trash:
            meta = load_metadata()
            for cid in ids:
                meta.get("custom_titles", {}).pop(cid, None)
                meta.get("custom_projects", {}).pop(cid, None)
                if cid in meta.get("pinned", []):
                    meta["pinned"].remove(cid)
            save_metadata(meta)

        self.send_json_response({"success": True, "deleted_count": deleted_count})

    def handle_restore(self, data):
        ids = data.get("ids", [])
        conv_id = data.get("id", "").strip()
        if conv_id and conv_id not in ids:
            ids.append(conv_id)

        restored_count = 0
        for cid in ids:
            src_dir = TRASH_DIR / cid
            if src_dir.exists() and src_dir.is_dir():
                dest_dir = BRAIN_DIR / cid
                try:
                    if dest_dir.exists():
                        shutil.rmtree(dest_dir)
                    shutil.move(str(src_dir), str(dest_dir))
                    restored_count += 1
                except Exception as e:
                    print(f"Erreur restauration {cid}: {e}")

        self.send_json_response({"success": True, "restored_count": restored_count})

    def handle_empty_trash(self):
        cleared_count = 0
        if TRASH_DIR.exists():
            for folder in TRASH_DIR.iterdir():
                if folder.is_dir():
                    try:
                        shutil.rmtree(folder)
                        PROJECT_CACHE.pop(folder.name, None)
                        cleared_count += 1
                    except Exception as e:
                        print(f"Erreur vidage {folder}: {e}")
        self.send_json_response({"success": True, "cleared_count": cleared_count})

    def handle_export(self, conv_id, query):
        export_format = query.get("format", ["md"])[0]
        in_trash = query.get("trash", ["0"])[0] == "1"
        conv_dir = (TRASH_DIR if in_trash else BRAIN_DIR) / conv_id

        if not conv_dir.exists():
            self.send_json_response({"error": "Introuvable"}, status=404)
            return

        log_file = conv_dir / ".system_generated" / "logs" / "transcript_full.jsonl"
        if not log_file.exists():
            log_file = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"

        if export_format == "jsonl" and log_file.exists():
            with open(log_file, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/jsonl")
            self.send_header("Content-Disposition", f"attachment; filename=antigravity_{conv_id}.jsonl")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_json_response({"error": "Format non supporté"}, status=400)


def run_server(port=DEFAULT_PORT):
    server_address = ("127.0.0.1", port)
    try:
        httpd = HTTPServer(server_address, AntigravityViewerHandler)
    except OSError:
        port += 1
        server_address = ("127.0.0.1", port)
        httpd = HTTPServer(server_address, AntigravityViewerHandler)

    url = f"http://localhost:{port}"
    print("=" * 65)
    print("  🌌 ANTIGRAVITY OFFLINE STUDIO & MANAGER")
    print("=" * 65)
    print(f"  [+] Serveur local actif sur : {url}")
    print(f"  [+] Dossier des sessions   : {BRAIN_DIR}")
    print("  [+] Tri par Projet         : ACTIF")
    print("  [+] Raisonnement           : Replié par défaut")
    print("=" * 65)

    try:
        webbrowser.open(url)
    except Exception:
        pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur...")
        httpd.server_close()


if __name__ == "__main__":
    p = DEFAULT_PORT
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        p = int(sys.argv[1])
    run_server(p)
