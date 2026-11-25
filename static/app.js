/**
 * Antigravity Offline Studio - Client Application
 * Visualisation et gestion complète des sessions hors-ligne
 * 100% autonome - Zéro dépendance externe
 */

document.addEventListener("DOMContentLoaded", () => {
    // État global
    const state = {
        conversations: [],
        filteredConversations: [],
        projects: [],
        viewLayout: "tree",    // 'tree' (groupé par dossier projet) ou 'flat' (liste continue)
        collapsedProjects: new Set(), // noms des projets repliés
        sortMode: "pinned_first", // 'pinned_first', 'date_desc', 'date_asc', 'project_asc', 'steps_desc'
        activeId: null,
        activeData: null,
        activeView: "chat",     // 'chat' ou 'artifacts'
        filterType: "all",      // 'all', 'pinned', 'artifacts', 'trash'
        searchQuery: "",
        showThinking: true,
        showTools: true,
        showSystem: false,
        selectMode: false,
        selectedIds: new Set(),
        trashCount: 0,
        // Modales
        deleteTargetId: null,
        deleteIsTrashAction: false,
        renameTargetId: null,
        projectTargetId: null
    };

    // Sélecteurs DOM
    const searchInput = document.getElementById("searchInput");
    const clearSearchBtn = document.getElementById("clearSearchBtn");
    const sortSelect = document.getElementById("sortSelect");
    const btnGroupProjects = document.getElementById("btnGroupProjects");
    const btnFlatList = document.getElementById("btnFlatList");

    const tabAll = document.getElementById("tabAll");
    const tabPinned = document.getElementById("tabPinned");
    const tabArtifacts = document.getElementById("tabArtifacts");
    const tabTrash = document.getElementById("tabTrash");
    const totalCountEl = document.getElementById("totalCount");
    const pinnedCountEl = document.getElementById("pinnedCount");
    const artifactsCountEl = document.getElementById("artifactsCount");
    const trashCountEl = document.getElementById("trashCount");
    const trashBanner = document.getElementById("trashBanner");
    const btnEmptyTrash = document.getElementById("btnEmptyTrash");

    const treeControlsBar = document.getElementById("treeControlsBar");
    const projectsCountLabel = document.getElementById("projectsCountLabel");
    const btnExpandAllProjects = document.getElementById("btnExpandAllProjects");
    const btnCollapseAllProjects = document.getElementById("btnCollapseAllProjects");

    const selectionBar = document.getElementById("selectionBar");
    const selectedCountEl = document.getElementById("selectedCount");
    const btnBulkDelete = document.getElementById("btnBulkDelete");
    const btnBulkCancel = document.getElementById("btnBulkCancel");
    const toggleSelectModeBtn = document.getElementById("toggleSelectModeBtn");

    const conversationsList = document.getElementById("conversationsList");
    const refreshBtn = document.getElementById("refreshBtn");
    const brainDirDisplay = document.getElementById("brainDirDisplay");

    const sessionHeader = document.getElementById("sessionHeader");
    const headerPinBtn = document.getElementById("headerPinBtn");
    const activeTitle = document.getElementById("activeTitle");
    const headerRenameBtn = document.getElementById("headerRenameBtn");
    const activeProjectBadge = document.getElementById("activeProjectBadge");
    const activeDate = document.getElementById("activeDate");
    const activeUuid = document.getElementById("activeUuid");
    const copyUuidBtn = document.getElementById("copyUuidBtn");
    const tokenStatBadge = document.getElementById("tokenStatBadge");
    const turnsCountEl = document.getElementById("turnsCount");
    const activeArtifactsCountEl = document.getElementById("activeArtifactsCount");
    const openFolderBtn = document.getElementById("openFolderBtn");
    const exportMarkdownBtn = document.getElementById("exportMarkdownBtn");
    const headerDeleteBtn = document.getElementById("headerDeleteBtn");

    const viewChatTab = document.getElementById("viewChatTab");
    const viewArtifactsTab = document.getElementById("viewArtifactsTab");
    const chatDisplayOptions = document.getElementById("chatDisplayOptions");
    const toggleThinking = document.getElementById("toggleThinking");
    const btnToggleAllThinking = document.getElementById("btnToggleAllThinking");
    const toggleTools = document.getElementById("toggleTools");
    const toggleSystem = document.getElementById("toggleSystem");

    const chatViewport = document.getElementById("chatViewport");
    const welcomePlaceholder = document.getElementById("welcomePlaceholder");
    const messagesStream = document.getElementById("messagesStream");

    const artifactsViewport = document.getElementById("artifactsViewport");
    const artifactsFileList = document.getElementById("artifactsFileList");
    const artifactsFilePreview = document.getElementById("artifactsFilePreview");

    // Modales
    const renameModal = document.getElementById("renameModal");
    const renameModalClose = document.getElementById("renameModalClose");
    const renameInput = document.getElementById("renameInput");
    const renameModalCancel = document.getElementById("renameModalCancel");
    const renameModalReset = document.getElementById("renameModalReset");
    const renameModalSave = document.getElementById("renameModalSave");

    const projectModal = document.getElementById("projectModal");
    const projectModalClose = document.getElementById("projectModalClose");
    const projectModalInput = document.getElementById("projectModalInput");
    const projectSuggestions = document.getElementById("projectSuggestions");
    const projectModalCancel = document.getElementById("projectModalCancel");
    const projectModalReset = document.getElementById("projectModalReset");
    const projectModalSave = document.getElementById("projectModalSave");

    const confirmDeleteModal = document.getElementById("confirmDeleteModal");
    const confirmDeleteClose = document.getElementById("confirmDeleteClose");
    const confirmDeleteTitle = document.getElementById("confirmDeleteTitle");
    const confirmDeleteMessage = document.getElementById("confirmDeleteMessage");
    const confirmDeleteCancel = document.getElementById("confirmDeleteCancel");
    const confirmDeleteConfirm = document.getElementById("confirmDeleteConfirm");

    // ============================================================
    // PARSER MARKDOWN AUTONOME
    // ============================================================
    function parseMarkdown(md) {
        if (!md) return "";

        const codeBlocks = [];
        let html = md.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (match, lang, code) => {
            const index = codeBlocks.length;
            const safeCode = escapeHtml(code.trim());
            const displayLang = lang ? lang.toUpperCase() : "TEXT";
            codeBlocks.push(`
                <pre><div class="code-block-header"><span>${displayLang}</span><button class="code-copy-btn" onclick="navigator.clipboard.writeText(decodeURIComponent('${encodeURIComponent(code.trim())}'))">Copier</button></div><code>${safeCode}</code></pre>
            `);
            return `__CODE_BLOCK_${index}__`;
        });

        html = escapeHtml(html);

        html = html.replace(/^> (.*$)/gim, '<blockquote>$1</blockquote>');
        html = html.replace(/^### (.*$)/gim, '<h3>$1</h3>');
        html = html.replace(/^## (.*$)/gim, '<h2>$1</h2>');
        html = html.replace(/^# (.*$)/gim, '<h1>$1</h1>');
        html = html.replace(/\*\*\*(.*?)\*\*\*/g, '<strong><em>$1</em></strong>');
        html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
        html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
        html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
        html = html.replace(/^\s*[-*]\s+(.*$)/gim, '<ul><li>$1</li></ul>');
        html = html.replace(/<\/ul>\s*<ul>/g, '');

        const lines = html.split('\n');
        const processedLines = lines.map(line => {
            const trimmed = line.trim();
            if (!trimmed) return '<br>';
            if (trimmed.startsWith('<h') || trimmed.startsWith('<ul') || trimmed.startsWith('<li') || trimmed.startsWith('<blockquote') || trimmed.startsWith('__CODE_BLOCK_')) {
                return line;
            }
            return `<p>${line}</p>`;
        });
        html = processedLines.join('\n');

        codeBlocks.forEach((block, idx) => {
            html = html.replace(`__CODE_BLOCK_${idx}__`, block);
            html = html.replace(`<p>__CODE_BLOCK_${idx}__</p>`, block);
        });

        return html;
    }

    function escapeHtml(str) {
        if (!str) return "";
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    // ============================================================
    // CHARGEMENT DES SESSIONS & STATUT
    // ============================================================
    async function loadStatus() {
        try {
            const res = await fetch("/api/status");
            const data = await res.json();
            if (data.brain_dir) {
                brainDirDisplay.textContent = data.brain_dir;
                brainDirDisplay.title = data.brain_dir;
            }
        } catch (e) {
            console.error("Erreur statut:", e);
        }
    }

    async function loadConversations() {
        conversationsList.innerHTML = `
            <div class="loading-state">
                <div class="spinner"></div>
                <p>Chargement des sessions...</p>
            </div>
        `;

        try {
            const isTrash = state.filterType === "trash" ? "1" : "0";
            const res = await fetch(`/api/conversations?trash=${isTrash}`);
            const data = await res.json();
            state.conversations = data.items || [];
            state.projects = data.projects || [];
            state.trashCount = data.trash_count || 0;

            if (projectSuggestions) {
                projectSuggestions.innerHTML = state.projects.map(p => `<option value="${escapeHtml(p.name)}">`).join("");
            }

            updateCounts();
            applyFilterAndSearch();
        } catch (err) {
            conversationsList.innerHTML = `
                <div class="loading-state" style="color: #f85149;">
                    <p>Impossible de joindre le serveur local.</p>
                </div>
            `;
        }
    }

    function updateCounts() {
        const total = state.conversations.length;
        const pinned = state.conversations.filter(c => c.is_pinned).length;
        const withArtifacts = state.conversations.filter(c => c.has_artifacts).length;

        if (state.filterType !== "trash") {
            totalCountEl.textContent = total;
            pinnedCountEl.textContent = pinned;
            artifactsCountEl.textContent = withArtifacts;
        }
        trashCountEl.textContent = state.trashCount;
        trashBanner.style.display = state.filterType === "trash" ? "flex" : "none";
    }

    function applyFilterAndSearch() {
        const query = state.searchQuery.toLowerCase();

        state.filteredConversations = state.conversations.filter(item => {
            if (state.filterType === "pinned" && !item.is_pinned) return false;
            if (state.filterType === "artifacts" && !item.has_artifacts) return false;

            if (query) {
                const combined = (
                    (item.title || "") + " " +
                    (item.auto_title || "") + " " +
                    (item.custom_title || "") + " " +
                    item.id + " " +
                    (item.project || "") + " " +
                    (item.prompt_preview || "")
                ).toLowerCase();
                return combined.includes(query);
            }
            return true;
        });

        sortConversations();
        renderConversationsView();
    }

    function sortConversations() {
        const mode = state.sortMode;

        state.filteredConversations.sort((a, b) => {
            // Priorité absolue au tri par Épinglées si mode pinned_first
            if (mode === "pinned_first" && state.filterType !== "trash") {
                if (a.is_pinned && !b.is_pinned) return -1;
                if (!a.is_pinned && b.is_pinned) return 1;
                return b.mtime - a.mtime;
            }

            if (mode === "date_desc") {
                return b.mtime - a.mtime;
            } else if (mode === "date_asc") {
                return a.mtime - b.mtime;
            } else if (mode === "project_asc") {
                const pComp = (a.project || "").localeCompare(b.project || "");
                if (pComp !== 0) return pComp;
                return b.mtime - a.mtime;
            } else if (mode === "steps_desc") {
                return b.step_count - a.step_count;
            }
            return 0;
        });
    }

    // ============================================================
    // RENDU DE LA LISTE : ARBORESCENCE (DOSSIERS) OU LISTE PLATE
    // ============================================================
    function renderConversationsView() {
        if (state.filteredConversations.length === 0) {
            const msg = state.filterType === "trash" ? "La corbeille est vide." : "Aucune session correspondante.";
            conversationsList.innerHTML = `
                <div class="loading-state">
                    <p>${msg}</p>
                </div>
            `;
            treeControlsBar.style.display = "none";
            return;
        }

        if (state.viewLayout === "flat" || state.filterType === "trash") {
            // Vue liste plate continue
            treeControlsBar.style.display = "none";
            conversationsList.innerHTML = state.filteredConversations.map(conv => renderConvItemHtml(conv)).join("");
            attachConvItemEvents(conversationsList);
        } else {
            // Vue arborescence groupée par Projet
            renderTreeView();
        }
    }

    function renderTreeView() {
        treeControlsBar.style.display = "flex";

        // Regrouper les sessions par projet
        const groups = {};
        const pinnedItems = [];

        state.filteredConversations.forEach(conv => {
            // Si tri épinglées actif, on regroupe les épinglées dans leur section dédiée au sommet
            if (state.sortMode === "pinned_first" && conv.is_pinned) {
                pinnedItems.push(conv);
            }

            const pName = conv.project || "Général / Sans projet";
            if (!groups[pName]) groups[pName] = [];
            groups[pName].push(conv);
        });

        const projectNames = Object.keys(groups).sort((a, b) => a.localeCompare(b));
        projectsCountLabel.textContent = `${projectNames.length} projet(s)`;

        let html = "";

        // Section dédiée aux épinglées en tête d'arbre
        if (pinnedItems.length > 0 && state.filterType !== "pinned") {
            const isPinnedCollapsed = state.collapsedProjects.has("__PINNED__") ? "collapsed" : "";
            html += `
                <div class="project-group pinned-group ${isPinnedCollapsed}" data-group="__PINNED__">
                    <div class="project-group-header" data-group="__PINNED__">
                        <div class="project-header-left">
                            <span class="tree-chevron">▾</span>
                            <span class="project-folder-icon">📌</span>
                            <span class="project-group-name">Sessions Épinglées</span>
                        </div>
                        <span class="project-group-count">${pinnedItems.length}</span>
                    </div>
                    <div class="project-group-items">
                        ${pinnedItems.map(conv => renderConvItemHtml(conv)).join("")}
                    </div>
                </div>
            `;
        }

        // Dossiers projets
        projectNames.forEach(pName => {
            const items = groups[pName];
            const isCollapsed = state.collapsedProjects.has(pName) ? "collapsed" : "";

            html += `
                <div class="project-group ${isCollapsed}" data-group="${escapeHtml(pName)}">
                    <div class="project-group-header" data-group="${escapeHtml(pName)}">
                        <div class="project-header-left">
                            <span class="tree-chevron">▾</span>
                            <span class="project-folder-icon">📁</span>
                            <span class="project-group-name">${escapeHtml(pName)}</span>
                        </div>
                        <span class="project-group-count">${items.length}</span>
                    </div>
                    <div class="project-group-items">
                        ${items.map(conv => renderConvItemHtml(conv)).join("")}
                    </div>
                </div>
            `;
        });

        conversationsList.innerHTML = html;
        attachConvItemEvents(conversationsList);
    }

    function renderConvItemHtml(conv) {
        const isActive = conv.id === state.activeId ? "active" : "";
        const isCustom = conv.custom_title ? "custom-renamed" : "";
        const isPinnedClass = conv.is_pinned ? "is-pinned-item" : "";
        const artifactBadge = conv.has_artifacts ? `<span class="badge badge-artifact">Fichiers</span>` : "";
        const stepsBadge = `<span class="badge badge-steps">${conv.step_count} étapes</span>`;
        const isChecked = state.selectedIds.has(conv.id) ? "checked" : "";
        const showCheckbox = state.selectMode ? `<input type="checkbox" class="conv-checkbox" data-id="${escapeHtml(conv.id)}" ${isChecked}>` : '';
        const isTrashView = state.filterType === "trash";

        const quickActions = isTrashView ? `
            <div class="conv-quick-actions">
                <button class="quick-btn" title="Restaurer" data-action="restore" data-id="${escapeHtml(conv.id)}">↩️</button>
                <button class="quick-btn quick-delete" title="Supprimer définitivement" data-action="delete-perm" data-id="${escapeHtml(conv.id)}">🗑️</button>
            </div>
        ` : `
            <div class="conv-quick-actions">
                <button class="quick-btn" title="${conv.is_pinned ? 'Désépingler' : 'Épingler'}" data-action="pin" data-id="${escapeHtml(conv.id)}">📌</button>
                <button class="quick-btn" title="Renommer" data-action="rename" data-id="${escapeHtml(conv.id)}">✏️</button>
                <button class="quick-btn quick-delete" title="Mettre à la corbeille" data-action="delete" data-id="${escapeHtml(conv.id)}">🗑️</button>
            </div>
        `;

        return `
            <div class="conv-item ${isActive} ${isCustom} ${isPinnedClass}" data-id="${escapeHtml(conv.id)}">
                ${showCheckbox}
                <div class="conv-content">
                    <div class="conv-title-row">
                        ${conv.is_pinned && !isTrashView ? '<span class="pin-icon">📌</span>' : ''}
                        <div class="conv-item-title">${escapeHtml(conv.title)}</div>
                    </div>
                    ${conv.prompt_preview ? `<div class="conv-item-snippet">${escapeHtml(conv.prompt_preview)}</div>` : ''}
                    <div class="conv-item-meta">
                        <span>${conv.date_formatted}</span>
                        <div class="conv-badges">
                            ${state.viewLayout === 'flat' ? `<span class="badge badge-project">📁 ${escapeHtml(conv.project)}</span>` : ''}
                            ${artifactBadge}
                            ${stepsBadge}
                        </div>
                    </div>
                </div>
                ${quickActions}
            </div>
        `;
    }

    function attachConvItemEvents(container) {
        container.querySelectorAll(".conv-item").forEach(el => {
            el.addEventListener("click", (e) => {
                if (e.target.classList.contains("conv-checkbox")) return;
                if (e.target.closest(".conv-quick-actions")) return;
                const id = el.dataset.id;
                selectConversation(id);
            });
        });

        container.querySelectorAll(".conv-checkbox").forEach(cb => {
            cb.addEventListener("change", () => {
                const id = cb.dataset.id;
                if (cb.checked) state.selectedIds.add(id);
                else state.selectedIds.delete(id);
                updateSelectionBar();
            });
        });
    }

    // Délégation des clics sur les en-têtes de groupes projets et les actions rapides (enregistrée une seule fois)
    conversationsList.addEventListener("click", (e) => {
        const quickBtn = e.target.closest(".quick-btn[data-action]");
        if (quickBtn) {
            e.stopPropagation();
            const action = quickBtn.dataset.action;
            const id = quickBtn.dataset.id;
            if (!id) return;
            if (action === "rename") {
                const conv = state.conversations.find(c => c.id === id);
                promptRename(id, conv ? conv.title : "");
            } else if (action === "pin") {
                togglePin(id);
            } else if (action === "delete") {
                promptDelete(id, false);
            } else if (action === "delete-perm") {
                promptDelete(id, true);
            } else if (action === "restore") {
                restoreConversation(id);
            }
            return;
        }

        const header = e.target.closest(".project-group-header");
        if (header) {
            const groupName = header.dataset.group !== undefined
                ? header.dataset.group
                : (header.closest(".project-group") ? header.closest(".project-group").dataset.group : "");
            if (groupName) {
                toggleProjectGroup(groupName);
            }
        }
    });

    // Toggle d'un groupe projet
    window.toggleProjectGroup = function(groupName) {
        if (state.collapsedProjects.has(groupName)) {
            state.collapsedProjects.delete(groupName);
        } else {
            state.collapsedProjects.add(groupName);
        }
        document.querySelectorAll(".project-group").forEach(groupEl => {
            if (groupEl.dataset.group === groupName) {
                groupEl.classList.toggle("collapsed");
            }
        });
    };

    // Tout déplier / tout replier les dossiers projets
    btnExpandAllProjects.addEventListener("click", () => {
        state.collapsedProjects.clear();
        document.querySelectorAll(".project-group").forEach(g => g.classList.remove("collapsed"));
    });

    btnCollapseAllProjects.addEventListener("click", () => {
        document.querySelectorAll(".project-group").forEach(g => {
            const grp = g.dataset.group;
            if (grp) state.collapsedProjects.add(grp);
            g.classList.add("collapsed");
        });
    });

    // Basculer mode Dossiers Projets vs Liste continue
    btnGroupProjects.addEventListener("click", () => {
        state.viewLayout = "tree";
        btnGroupProjects.classList.add("active");
        btnFlatList.classList.remove("active");
        renderConversationsView();
    });

    btnFlatList.addEventListener("click", () => {
        state.viewLayout = "flat";
        btnFlatList.classList.add("active");
        btnGroupProjects.classList.remove("active");
        renderConversationsView();
    });

    function updateSelectionBar() {
        const count = state.selectedIds.size;
        selectedCountEl.textContent = count;
        if (state.selectMode && count > 0) {
            selectionBar.style.display = "flex";
        } else if (!state.selectMode) {
            selectionBar.style.display = "none";
        }
    }

    // ============================================================
    // CHARGEMENT & AFFICHAGE D'UNE CONVERSATION
    // ============================================================
    async function selectConversation(convId) {
        if (state.activeId === convId && state.activeData) return;

        state.activeId = convId;

        // Mise à jour de la classe active dans le DOM
        document.querySelectorAll(".conv-item").forEach(item => {
            if (item.dataset.id === convId) item.classList.add("active");
            else item.classList.remove("active");
        });

        welcomePlaceholder.style.display = "none";
        messagesStream.style.display = "flex";
        messagesStream.innerHTML = `
            <div class="loading-state">
                <div class="spinner"></div>
                <p>Chargement des échanges...</p>
            </div>
        `;

        try {
            const isTrash = state.filterType === "trash" ? "1" : "0";
            const res = await fetch(`/api/conversation/${convId}?trash=${isTrash}`);
            if (!res.ok) throw new Error("Erreur chargement");
            const data = await res.json();
            state.activeData = data;

            const currentItem = state.conversations.find(c => c.id === convId);
            sessionHeader.style.display = "flex";
            chatDisplayOptions.style.display = "flex";

            // Titre principal : Nom du Projet (ou titre personnalisé)
            const title = data.title || data.custom_title || data.project || (currentItem ? currentItem.title : convId);
            activeTitle.textContent = title;
            activeDate.textContent = currentItem ? currentItem.date_formatted : "";
            activeUuid.textContent = convId;
            turnsCountEl.textContent = data.turns ? data.turns.length : 0;
            activeArtifactsCountEl.textContent = data.artifacts ? data.artifacts.length : 0;

            // Sous-titre dans l'en-tête : Extrait du message de la session
            const activePromptSubtitle = document.getElementById("activePromptSubtitle");
            const firstPrompt = (data.turns && data.turns[0] && data.turns[0].user_message) ? data.turns[0].user_message.text : (currentItem ? currentItem.prompt_preview : "");
            if (activePromptSubtitle) {
                if (firstPrompt) {
                    activePromptSubtitle.textContent = `💬 ${firstPrompt.replace(/\n/g, ' ')}`;
                    activePromptSubtitle.style.display = "block";
                    activePromptSubtitle.title = firstPrompt;
                } else {
                    activePromptSubtitle.style.display = "none";
                }
            }

            const projName = data.project || (currentItem ? currentItem.project : "Général");
            activeProjectBadge.textContent = `📁 ${projName}`;
            activeProjectBadge.title = `Projet: ${projName} (Cliquer pour changer)`;

            const tStats = data.tokens_stats || {};
            const totalTokens = (tStats.input_tokens || 0) + (tStats.output_tokens || 0);
            tokenStatBadge.textContent = totalTokens > 0 ? `${totalTokens.toLocaleString()} tokens` : `${data.turns.length} tours`;

            if (data.is_pinned) {
                headerPinBtn.classList.add("active");
                headerPinBtn.title = "Désépingler";
            } else {
                headerPinBtn.classList.remove("active");
                headerPinBtn.title = "Épingler";
            }

            if (data.is_trash) {
                headerDeleteBtn.textContent = "Supprimer définitivement";
            } else {
                headerDeleteBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
                        <polyline points="3 6 5 6 21 6"></polyline>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>
                    </svg>
                    Supprimer
                `;
            }

            renderActiveView();
        } catch (err) {
            messagesStream.innerHTML = `
                <div class="loading-state" style="color: #f85149;">
                    <p>Erreur lors du chargement de la session.</p>
                </div>
            `;
        }
    }

    function renderActiveView() {
        if (state.activeView === "chat") {
            chatViewport.style.display = "flex";
            artifactsViewport.style.display = "none";
            viewChatTab.classList.add("active");
            viewArtifactsTab.classList.remove("active");
            renderChat();
        } else {
            chatViewport.style.display = "none";
            artifactsViewport.style.display = "flex";
            viewChatTab.classList.remove("active");
            viewArtifactsTab.classList.add("active");
            renderArtifacts();
        }
    }

    function renderChat() {
        if (!state.activeData || !state.activeData.turns) return;

        const turns = state.activeData.turns;
        if (turns.length === 0) {
            messagesStream.innerHTML = `
                <div class="loading-state">
                    <p>Aucun message dans cette session.</p>
                </div>
            `;
            return;
        }

        let html = "";

        turns.forEach((turn) => {
            html += `<div class="chat-turn" id="${turn.id}">`;

            if (turn.user_message) {
                const userText = turn.user_message.text;
                const rawPayload = turn.user_message.raw;
                html += `
                    <div class="user-msg-container">
                        <div class="user-msg-bubble">
                            <div class="user-msg-header">
                                <span><strong>Vous</strong></span>
                                <span>${turn.created_at ? formatIsoDate(turn.created_at) : ''}</span>
                            </div>
                            <div class="user-msg-text">${escapeHtml(userText)}</div>
                            ${rawPayload && rawPayload !== userText ? `
                                <button class="raw-payload-toggle" onclick="toggleRawPayload('${turn.id}')">Afficher payload brut</button>
                                <div class="raw-payload-box" id="raw_${turn.id}">${escapeHtml(rawPayload)}</div>
                            ` : ''}
                        </div>
                    </div>
                `;
            }

            html += `<div class="assistant-section">`;
            html += `
                <div class="assistant-avatar-row">
                    <div class="assistant-avatar">🌌</div>
                    <span>Antigravity</span>
                </div>
            `;

            // Pensée & Outils REPLIÉS PAR DÉFAUT
            if (turn.intermediate_steps && turn.intermediate_steps.length > 0) {
                turn.intermediate_steps.forEach((step) => {
                    // PENSÉE REPLIÉE PAR DÉFAUT
                    if (step.thinking && state.showThinking) {
                        html += `
                            <div class="thinking-card collapsed">
                                <div class="thinking-header" onclick="this.parentElement.classList.toggle('collapsed');">
                                    <div class="thinking-header-left">
                                        <span>🧠 Pensée & Raisonnement</span>
                                        <span class="thinking-summary-pill">(cliquer pour déplier)</span>
                                    </div>
                                    <span class="arrow-icon">▸</span>
                                </div>
                                <div class="thinking-content">${escapeHtml(step.thinking)}</div>
                            </div>
                        `;
                    }

                    // OUTIL REPLIÉ PAR DÉFAUT
                    if (step.tool_calls && step.tool_calls.length > 0 && state.showTools) {
                        step.tool_calls.forEach(tc => {
                            const name = tc.name || "outil";
                            const args = JSON.stringify(tc.args || {}, null, 2);
                            const summary = (tc.args && tc.args.toolSummary) ? tc.args.toolSummary : "";
                            const output = step.tool_output || "";

                            html += `
                                <div class="tool-card collapsed">
                                    <div class="tool-header" onclick="this.parentElement.classList.toggle('collapsed');">
                                        <div style="display:flex; align-items:center; gap:8px;">
                                            <span class="tool-name-badge">${escapeHtml(name)}</span>
                                            ${summary ? `<span class="tool-summary">${escapeHtml(summary)}</span>` : ''}
                                        </div>
                                        <span class="arrow-icon">▸</span>
                                    </div>
                                    <div class="tool-body">
                                        <div>
                                            <div style="font-size:10.5px; color:#8b949e; margin-bottom:4px;">Arguments :</div>
                                            <pre class="tool-args-pre"><code>${escapeHtml(args)}</code></pre>
                                        </div>
                                        ${output ? `
                                            <div>
                                                <div style="font-size:10.5px; color:#8b949e; margin-bottom:4px;">Sortie :</div>
                                                <pre class="tool-output-pre"><code>${escapeHtml(output)}</code></pre>
                                            </div>
                                        ` : ''}
                                    </div>
                                </div>
                            `;
                        });
                    }

                    if (step.type === "system" && state.showSystem) {
                        html += `
                            <div style="font-size:11.5px; color:#8b949e; background:#161b22; padding:8px 12px; border-radius:6px; border:1px solid #30363d;">
                                <strong>Message Système:</strong> ${escapeHtml(step.content)}
                            </div>
                        `;
                    }
                });
            }

            if (turn.assistant_responses && turn.assistant_responses.length > 0) {
                turn.assistant_responses.forEach(resp => {
                    const parsedMarkdown = parseMarkdown(resp.text);
                    html += `
                        <div class="assistant-response-bubble markdown-body">
                            ${parsedMarkdown}
                        </div>
                    `;
                });
            }

            html += `</div>`;
            html += `</div>`;
        });

        messagesStream.innerHTML = html;
    }

    // ============================================================
    // VUE ARTÉFACTS & FICHIERS
    // ============================================================
    function renderArtifacts() {
        if (!state.activeData) return;
        const artifacts = state.activeData.artifacts || [];

        if (artifacts.length === 0) {
            artifactsFileList.innerHTML = `<div style="padding:16px; color:#8b949e; font-size:12px;">Aucun fichier généré dans cette session.</div>`;
            artifactsFilePreview.innerHTML = `<div class="preview-empty">Aucun fichier à prévisualiser.</div>`;
            return;
        }

        artifactsFileList.innerHTML = artifacts.map((art, idx) => {
            const icon = getFileIcon(art.ext);
            return `
                <div class="artifact-file-item ${idx === 0 ? 'active' : ''}" data-rel="${escapeHtml(art.relative_path)}" data-ext="${art.ext}">
                    <span class="artifact-icon">${icon}</span>
                    <span>${escapeHtml(art.name)}</span>
                </div>
            `;
        }).join("");

        artifactsFileList.querySelectorAll(".artifact-file-item").forEach(el => {
            el.addEventListener("click", () => {
                artifactsFileList.querySelectorAll(".artifact-file-item").forEach(x => x.classList.remove("active"));
                el.classList.add("active");
                loadArtifactContent(el.dataset.rel, el.dataset.ext);
            });
        });

        loadArtifactContent(artifacts[0].relative_path, artifacts[0].ext);
    }

    async function loadArtifactContent(relPath, ext) {
        artifactsFilePreview.innerHTML = `
            <div class="loading-state">
                <div class="spinner"></div>
                <p>Chargement du document...</p>
            </div>
        `;

        try {
            const isTrash = state.filterType === "trash" ? "1" : "0";
            const res = await fetch(`/api/artifact?id=${encodeURIComponent(state.activeId)}&file=${encodeURIComponent(relPath)}&trash=${isTrash}`);
            if (!res.ok) throw new Error("Introuvable");
            const data = await res.json();

            const isMarkdown = ext === ".md";
            const rendered = isMarkdown ? `<div class="markdown-body">${parseMarkdown(data.content)}</div>` : `<pre style="background:#10141a; padding:16px; border-radius:8px; overflow-x:auto;"><code>${escapeHtml(data.content)}</code></pre>`;

            artifactsFilePreview.innerHTML = `
                <div class="preview-file-header">
                    <div class="preview-file-title">${escapeHtml(data.filename)}</div>
                    <button class="action-btn" onclick="navigator.clipboard.writeText(decodeURIComponent('${encodeURIComponent(data.content)}'))">
                        Copier le contenu
                    </button>
                </div>
                ${rendered}
            `;
        } catch (e) {
            artifactsFilePreview.innerHTML = `<div class="preview-empty" style="color:#f85149;">Impossible de charger ce fichier.</div>`;
        }
    }

    function getFileIcon(ext) {
        switch (ext) {
            case ".md": return "📝";
            case ".py": return "🐍";
            case ".js":
            case ".ts": return "⚡";
            case ".json": return "📦";
            case ".html": return "🌐";
            case ".bat": return "⚙️";
            default: return "📄";
        }
    }

    function formatIsoDate(isoStr) {
        try {
            const d = new Date(isoStr);
            return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        } catch {
            return "";
        }
    }

    window.toggleRawPayload = function(turnId) {
        const el = document.getElementById(`raw_${turnId}`);
        if (el) el.style.display = el.style.display === "block" ? "none" : "block";
    };

    // ============================================================
    // GESTION : PROJET, ÉPINGLER, RENOMMER, SUPPRIMER
    // ============================================================

    // Changement de projet
    activeProjectBadge.addEventListener("click", () => {
        if (!state.activeId) return;
        state.projectTargetId = state.activeId;
        const currentItem = state.conversations.find(c => c.id === state.activeId);
        projectModalInput.value = currentItem ? currentItem.project : "";
        projectModal.style.display = "flex";
        projectModalInput.focus();
    });

    projectModalClose.addEventListener("click", () => projectModal.style.display = "none");
    projectModalCancel.addEventListener("click", () => projectModal.style.display = "none");

    projectModalReset.addEventListener("click", async () => {
        if (!state.projectTargetId) return;
        await saveProject(state.projectTargetId, "");
        projectModal.style.display = "none";
    });

    projectModalSave.addEventListener("click", async () => {
        if (!state.projectTargetId) return;
        const newProj = projectModalInput.value.trim();
        await saveProject(state.projectTargetId, newProj);
        projectModal.style.display = "none";
    });

    async function saveProject(id, proj) {
        try {
            const res = await fetch("/api/conversations/set-project", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id, project: proj })
            });
            const data = await res.json();
            if (data.success) {
                loadConversations();
                if (state.activeId === id) {
                    activeProjectBadge.textContent = `📁 ${data.project || "Général"}`;
                }
            }
        } catch (e) {
            console.error("Erreur projet:", e);
        }
    }

    // Épingler
    window.togglePin = async function(id) {
        try {
            const res = await fetch("/api/conversations/pin", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id })
            });
            const data = await res.json();
            if (data.success) {
                const item = state.conversations.find(c => c.id === id);
                if (item) item.is_pinned = data.is_pinned;
                if (state.activeId === id) {
                    if (data.is_pinned) headerPinBtn.classList.add("active");
                    else headerPinBtn.classList.remove("active");
                }
                loadConversations();
            }
        } catch (e) {
            console.error("Erreur pin:", e);
        }
    };

    headerPinBtn.addEventListener("click", () => {
        if (state.activeId) togglePin(state.activeId);
    });

    // Renommer
    window.promptRename = function(id, currentTitle) {
        state.renameTargetId = id;
        renameInput.value = currentTitle;
        renameModal.style.display = "flex";
        renameInput.focus();
    };

    headerRenameBtn.addEventListener("click", () => {
        if (state.activeId) promptRename(state.activeId, activeTitle.textContent);
    });

    activeTitle.addEventListener("click", () => {
        if (state.activeId) promptRename(state.activeId, activeTitle.textContent);
    });

    renameModalClose.addEventListener("click", () => renameModal.style.display = "none");
    renameModalCancel.addEventListener("click", () => renameModal.style.display = "none");

    renameModalReset.addEventListener("click", async () => {
        if (!state.renameTargetId) return;
        await saveRename(state.renameTargetId, "");
        renameModal.style.display = "none";
    });

    renameModalSave.addEventListener("click", async () => {
        if (!state.renameTargetId) return;
        const newTitle = renameInput.value.trim();
        await saveRename(state.renameTargetId, newTitle);
        renameModal.style.display = "none";
    });

    async function saveRename(id, title) {
        try {
            const res = await fetch("/api/conversations/rename", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id, title })
            });
            const data = await res.json();
            if (data.success) {
                const item = state.conversations.find(c => c.id === id);
                if (item) {
                    item.custom_title = title;
                    item.title = title || item.auto_title;
                }
                if (state.activeId === id) {
                    activeTitle.textContent = title || (item ? item.auto_title : id);
                }
                renderConversationsView();
            }
        } catch (e) {
            console.error("Erreur renommage:", e);
        }
    }

    // Supprimer
    window.promptDelete = function(id, isPermanent) {
        state.deleteTargetId = id;
        state.deleteIsTrashAction = isPermanent;
        confirmDeleteTitle.textContent = isPermanent ? "Supprimer définitivement ?" : "Mettre à la corbeille ?";
        confirmDeleteMessage.textContent = isPermanent 
            ? "Cette action est irréversible. Le dossier de cette session sera définitivement effacé du disque." 
            : "La conversation sera déplacée dans la Corbeille locale.";
        confirmDeleteModal.style.display = "flex";
    };

    headerDeleteBtn.addEventListener("click", () => {
        if (state.activeId) promptDelete(state.activeId, state.filterType === "trash");
    });

    confirmDeleteClose.addEventListener("click", () => confirmDeleteModal.style.display = "none");
    confirmDeleteCancel.addEventListener("click", () => confirmDeleteModal.style.display = "none");

    confirmDeleteConfirm.addEventListener("click", async () => {
        confirmDeleteModal.style.display = "none";
        if (!state.deleteTargetId) return;

        try {
            const res = await fetch("/api/conversations/delete", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    id: state.deleteTargetId,
                    permanent: state.deleteIsTrashAction,
                    trash: state.filterType === "trash"
                })
            });
            const data = await res.json();
            if (data.success) {
                if (state.activeId === state.deleteTargetId) {
                    state.activeId = null;
                    state.activeData = null;
                    sessionHeader.style.display = "none";
                    chatDisplayOptions.style.display = "none";
                    messagesStream.style.display = "none";
                    welcomePlaceholder.style.display = "flex";
                }
                loadConversations();
            }
        } catch (e) {
            console.error("Erreur suppression:", e);
        }
    });

    window.restoreConversation = async function(id) {
        try {
            const res = await fetch("/api/conversations/restore", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id })
            });
            const data = await res.json();
            if (data.success) {
                if (state.activeId === id) {
                    state.activeId = null;
                    state.activeData = null;
                    sessionHeader.style.display = "none";
                    welcomePlaceholder.style.display = "flex";
                }
                loadConversations();
            }
        } catch (e) {
            console.error("Erreur restauration:", e);
        }
    };

    btnEmptyTrash.addEventListener("click", async () => {
        if (!confirm("Voulez-vous vider définitivement toute la corbeille ?")) return;
        try {
            const res = await fetch("/api/conversations/empty-trash", { method: "POST" });
            const data = await res.json();
            if (data.success) {
                state.activeId = null;
                state.activeData = null;
                sessionHeader.style.display = "none";
                welcomePlaceholder.style.display = "flex";
                loadConversations();
            }
        } catch (e) {
            console.error("Erreur vidage corbeille:", e);
        }
    });

    // Multi-sélection
    toggleSelectModeBtn.addEventListener("click", () => {
        state.selectMode = !state.selectMode;
        toggleSelectModeBtn.style.color = state.selectMode ? "var(--accent-blue)" : "var(--text-secondary)";
        if (!state.selectMode) state.selectedIds.clear();
        updateSelectionBar();
        renderConversationsView();
    });

    btnBulkCancel.addEventListener("click", () => {
        state.selectedIds.clear();
        state.selectMode = false;
        toggleSelectModeBtn.style.color = "var(--text-secondary)";
        updateSelectionBar();
        renderConversationsView();
    });

    btnBulkDelete.addEventListener("click", async () => {
        const count = state.selectedIds.size;
        if (count === 0) return;
        const isTrash = state.filterType === "trash";
        const msg = isTrash 
            ? `Supprimer définitivement ces ${count} conversations ?` 
            : `Déplacer ces ${count} conversations dans la corbeille ?`;

        if (!confirm(msg)) return;

        try {
            const res = await fetch("/api/conversations/delete", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    ids: Array.from(state.selectedIds),
                    permanent: isTrash,
                    trash: isTrash
                })
            });
            const data = await res.json();
            if (data.success) {
                state.selectedIds.clear();
                state.selectMode = false;
                toggleSelectModeBtn.style.color = "var(--text-secondary)";
                updateSelectionBar();
                loadConversations();
            }
        } catch (e) {
            console.error("Erreur suppression groupée:", e);
        }
    });

    // ============================================================
    // ÉCOUTEURS NAVIGATION & TRI
    // ============================================================

    // Sélecteur de Tri
    sortSelect.addEventListener("change", (e) => {
        state.sortMode = e.target.value;
        applyFilterAndSearch();
    });

    // Recherche
    searchInput.addEventListener("input", (e) => {
        state.searchQuery = e.target.value;
        clearSearchBtn.style.display = state.searchQuery ? "block" : "none";
        applyFilterAndSearch();
    });

    clearSearchBtn.addEventListener("click", () => {
        searchInput.value = "";
        state.searchQuery = "";
        clearSearchBtn.style.display = "none";
        applyFilterAndSearch();
    });

    // Onglets catégories
    tabAll.addEventListener("click", () => setActiveTab("all", tabAll));
    tabPinned.addEventListener("click", () => setActiveTab("pinned", tabPinned));
    tabArtifacts.addEventListener("click", () => setActiveTab("artifacts", tabArtifacts));
    tabTrash.addEventListener("click", () => setActiveTab("trash", tabTrash));

    function setActiveTab(type, el) {
        state.filterType = type;
        [tabAll, tabPinned, tabArtifacts, tabTrash].forEach(t => t.classList.remove("active"));
        el.classList.add("active");
        loadConversations();
    }

    viewChatTab.addEventListener("click", () => {
        state.activeView = "chat";
        renderActiveView();
    });

    viewArtifactsTab.addEventListener("click", () => {
        state.activeView = "artifacts";
        renderActiveView();
    });

    // Déplier/Replier toutes les pensées
    let allThinkingExpanded = false;
    btnToggleAllThinking.addEventListener("click", () => {
        allThinkingExpanded = !allThinkingExpanded;
        const cards = messagesStream.querySelectorAll(".thinking-card");
        cards.forEach(c => {
            if (allThinkingExpanded) c.classList.remove("collapsed");
            else c.classList.add("collapsed");
        });
        btnToggleAllThinking.textContent = allThinkingExpanded ? "Tout replier les pensées" : "Tout déplier les pensées";
    });

    toggleThinking.addEventListener("change", (e) => {
        state.showThinking = e.target.checked;
        if (state.activeView === "chat") renderChat();
    });

    toggleTools.addEventListener("change", (e) => {
        state.showTools = e.target.checked;
        if (state.activeView === "chat") renderChat();
    });

    toggleSystem.addEventListener("change", (e) => {
        state.showSystem = e.target.checked;
        if (state.activeView === "chat") renderChat();
    });

    refreshBtn.addEventListener("click", () => loadConversations());

    copyUuidBtn.addEventListener("click", () => {
        if (state.activeId) {
            navigator.clipboard.writeText(state.activeId);
            const originalTitle = copyUuidBtn.title;
            copyUuidBtn.title = "Copié !";
            setTimeout(() => copyUuidBtn.title = originalTitle, 2000);
        }
    });

    openFolderBtn.addEventListener("click", async () => {
        if (!state.activeId) return;
        try {
            await fetch("/api/open-folder", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ 
                    id: state.activeId, 
                    trash: state.filterType === "trash" 
                })
            });
        } catch (e) {
            console.error("Erreur ouverture dossier:", e);
        }
    });

    exportMarkdownBtn.addEventListener("click", () => {
        if (!state.activeData || !state.activeData.turns) return;

        let mdContent = `# Conversation Antigravity - ${state.activeData.custom_title || state.activeId}\n`;
        mdContent += `*Projet : ${state.activeData.project || 'Général'}*\n\n`;

        state.activeData.turns.forEach((turn) => {
            if (turn.user_message) {
                mdContent += `## Utilisateur (${turn.created_at || ''})\n\n${turn.user_message.text}\n\n`;
            }
            if (turn.assistant_responses) {
                turn.assistant_responses.forEach(r => {
                    mdContent += `## Antigravity\n\n${r.text}\n\n---\n\n`;
                });
            }
        });

        const blob = new Blob([mdContent], { type: "text/markdown;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `antigravity_${state.activeId}.md`;
        a.click();
        URL.revokeObjectURL(url);
    });

    // Démarrage initial
    loadStatus();
    loadConversations();
});
