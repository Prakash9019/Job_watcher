/**
 * Job Watcher Dashboard - Client Application
 * Handles job filtering, tab switching, search, sorting, pagination,
 * and asynchronous background synchronization with real-time log polling.
 */

(function () {
    "use strict";

    // Application State
    const state = {
        allJobs: [],
        jobs24h: [],
        jobs4h: [],
        jobs2h: [],
        activeTab: "all",  // "all" | "24h" | "4h" | "2h"
        searchTerm: "",
        selectedPlatform: "",
        sortBy: "date-desc",
        under100AppsOnly: false,
        pageSize: 50,
        displayedCount: 50,
        isSyncing: false,
        nextScheduledRun: null,
        syncPollTimer: null,
    };

    // DOM Elements
    const elements = {
        syncBtn: document.getElementById("syncBtn"),
        sync2hBtn: document.getElementById("sync2hBtn"),
        syncBtnLabel: document.getElementById("syncBtnLabel"),
        syncIcon: document.querySelector(".icon-refresh"),
        syncIndicator: document.getElementById("syncIndicator"),
        syncStatusText: document.getElementById("syncStatusText"),
        nextSyncTime: document.getElementById("nextSyncTime"),
        lastSyncTime: document.getElementById("lastSyncTime"),
        toggleLogsBtn: document.getElementById("toggleLogsBtn"),
        syncDrawer: document.getElementById("syncDrawer"),
        closeDrawerBtn: document.getElementById("closeDrawerBtn"),
        platformGrid: document.getElementById("platformGrid"),
        terminalOutput: document.getElementById("terminalOutput"),
        clearLogsBtn: document.getElementById("clearLogsBtn"),

        statTotalAll: document.getElementById("statTotalAll"),
        statTotal24h: document.getElementById("statTotal24h"),
        statTotal4h: document.getElementById("statTotal4h"),
        statTotal2h: document.getElementById("statTotal2h"),
        statScheduler: document.getElementById("statScheduler"),

        tabAll: document.getElementById("tabAll"),
        tab24h: document.getElementById("tab24h"),
        tab4h: document.getElementById("tab4h"),
        tab2h: document.getElementById("tab2h"),
        tabCountAll: document.getElementById("tabCountAll"),
        tabCount24h: document.getElementById("tabCount24h"),
        tabCount4h: document.getElementById("tabCount4h"),
        tabCount2h: document.getElementById("tabCount2h"),

        searchInput: document.getElementById("searchInput"),
        clearSearchBtn: document.getElementById("clearSearchBtn"),
        platformFilter: document.getElementById("platformFilter"),
        under100AppsFilter: document.getElementById("under100AppsFilter"),
        sortBy: document.getElementById("sortBy"),
        resultsCounter: document.getElementById("resultsCounter"),
        resultsHint: document.getElementById("resultsHint"),

        jobsTableBody: document.getElementById("jobsTableBody"),
        paginationFooter: document.getElementById("paginationFooter"),
        loadMoreBtn: document.getElementById("loadMoreBtn"),
        toast: document.getElementById("toast"),
        toastMessage: document.getElementById("toastMessage"),
    };

    // Helpers
    function showToast(message, duration = 4000) {
        elements.toastMessage.textContent = message;
        elements.toast.classList.remove("hidden");
        setTimeout(() => {
            elements.toast.classList.add("hidden");
        }, duration);
    }

    function formatTime(isoString) {
        if (!isoString) return "Never";
        try {
            const date = new Date(isoString);
            return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
        } catch {
            return isoString;
        }
    }

    function updateCountdown() {
        if (!elements.nextSyncTime) return;
        if (state.isSyncing) {
            elements.nextSyncTime.textContent = "Sync running...";
            return;
        }
        if (!state.nextScheduledRun) {
            elements.nextSyncTime.textContent = "Auto-sync: every 5m";
            return;
        }
        try {
            const next = new Date(state.nextScheduledRun).getTime();
            const now = Date.now();
            const diffSec = Math.round((next - now) / 1000);
            if (diffSec <= 0) {
                elements.nextSyncTime.textContent = "Auto-sync: soon";
            } else {
                const mins = Math.floor(diffSec / 60);
                const secs = diffSec % 60;
                elements.nextSyncTime.textContent = `Next auto-sync: in ${mins}m ${secs < 10 ? '0' : ''}${secs}s`;
            }
        } catch {
            elements.nextSyncTime.textContent = "Auto-sync: every 5m";
        }
    }

    function getPlatformSlug(name) {
        return (name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
    }

    function formatDomain(url) {
        try {
            const parsed = new URL(url);
            return parsed.hostname.replace("www.", "");
        } catch {
            return "";
        }
    }

    /**
     * Parses any job date string (ISO, relative like "10 minutes ago", "3 hours ago", "today")
     * into a precise epoch timestamp in milliseconds for rock-solid sorting.
     */
    function parseJobTimestamp(job) {
        if (!job) return 0;
        const p = String(job.posted_at || "").trim().toLowerCase();
        const now = Date.now();

        if (p && p !== "unknown" && p !== "none" && p !== "nan") {
            const mMin = p.match(/(\d+)\s*minute/);
            if (mMin) return now - parseInt(mMin[1], 10) * 60 * 1000;

            const mHr = p.match(/(\d+)\s*hour/);
            if (mHr) return now - parseInt(mHr[1], 10) * 3600 * 1000;

            const mDay = p.match(/(\d+)\s*day/);
            if (mDay) return now - parseInt(mDay[1], 10) * 86400 * 1000;

            if (p === "just now" || p === "today") return now;
            if (p === "yesterday") return now - 86400 * 1000;

            const parsed = Date.parse(p.replace(" ", "T"));
            if (!isNaN(parsed)) return parsed;
        }

        if (job.discovered_at) {
            const parsedDisc = Date.parse(job.discovered_at);
            if (!isNaN(parsedDisc)) return parsedDisc;
        }

        return 0;
    }

    function formatPostedDate(posted) {
        if (!posted || posted === "Unknown" || posted === "None") {
            return '<span class="posted-time">Date unstated</span>';
        }
        const lower = String(posted).toLowerCase();
        if (lower.includes("minute") || lower.includes("hour") || lower.includes("just now") || lower.includes("today")) {
            return `<span class="posted-time today">${posted}</span>`;
        }
        try {
            const d = new Date(posted);
            if (!isNaN(d.getTime())) {
                const now = new Date();
                const diffHours = (now - d) / (1000 * 60 * 60);
                if (diffHours <= 4) {
                    return `<span class="posted-time today">${d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} (${Math.max(1, Math.round(diffHours * 60))}m ago)</span>`;
                }
                if (diffHours <= 24) {
                    return `<span class="posted-time today">${d.toLocaleDateString()} (${Math.max(1, Math.round(diffHours))}h ago)</span>`;
                }
                return `<span class="posted-time">${d.toLocaleDateString()}</span>`;
            }
        } catch {}
        return `<span class="posted-time">${posted}</span>`;
    }

    function getScoreBadge(score) {
        const num = parseInt(score, 10);
        if (isNaN(num)) return '<span class="score-pill low">-</span>';
        if (num >= 80) return `<span class="score-pill high">${num}</span>`;
        if (num >= 40) return `<span class="score-pill mid">${num}</span>`;
        return `<span class="score-pill low">${num}</span>`;
    }

    // Data Fetching
    async function fetchJobs() {
        try {
            const res = await fetch("/api/jobs");
            if (!res.ok) throw new Error("Failed to load jobs");
            const data = await res.json();

            state.allJobs = data.all_jobs || [];
            state.jobs24h = data.jobs_24h || [];
            state.jobs4h = data.jobs_4h || [];
            state.jobs2h = data.jobs_2h || [];

            if (elements.statTotalAll) elements.statTotalAll.textContent = state.allJobs.length;
            if (elements.statTotal24h) elements.statTotal24h.textContent = state.jobs24h.length;
            if (elements.statTotal4h) elements.statTotal4h.textContent = state.jobs4h.length;
            if (elements.statTotal2h) elements.statTotal2h.textContent = state.jobs2h.length;

            if (elements.tabCountAll) elements.tabCountAll.textContent = state.allJobs.length;
            if (elements.tabCount24h) elements.tabCount24h.textContent = state.jobs24h.length;
            if (elements.tabCount4h) elements.tabCount4h.textContent = state.jobs4h.length;
            if (elements.tabCount2h) elements.tabCount2h.textContent = state.jobs2h.length;

            populatePlatformFilter();
            renderJobs();
        } catch (err) {
            elements.jobsTableBody.innerHTML = `
                <tr>
                    <td colspan="8" class="empty-state">
                        Failed to load jobs: ${err.message}. Ensure backend is running.
                    </td>
                </tr>
            `;
        }
    }

    function getActiveJobList() {
        if (state.activeTab === "2h") return state.jobs2h;
        if (state.activeTab === "4h") return state.jobs4h;
        if (state.activeTab === "24h") return state.jobs24h;
        return state.allJobs;
    }

    function populatePlatformFilter() {
        const currentSelection = elements.platformFilter.value;
        const activeList = getActiveJobList();
        
        const platforms = new Set();
        activeList.forEach(j => {
            if (j.source) platforms.add(j.source);
        });

        const sorted = Array.from(platforms).sort();
        let optionsHtml = '<option value="">All Platforms</option>';
        sorted.forEach(p => {
            const selected = p === currentSelection ? "selected" : "";
            optionsHtml += `<option value="${p}" ${selected}>${p}</option>`;
        });
        elements.platformFilter.innerHTML = optionsHtml;
    }

    // Filtering & Sorting
    function getFilteredJobs() {
        const sourceList = getActiveJobList();
        const q = state.searchTerm.toLowerCase().trim();

        let filtered = sourceList.filter(job => {
            if (state.selectedPlatform && job.source !== state.selectedPlatform) {
                return false;
            }
            if (state.under100AppsOnly) {
                const apps = job.applicants;
                if (apps !== undefined && apps !== null && apps !== "n/a") {
                    if (typeof apps === "number" && apps > 100) return false;
                }
            }
            if (q) {
                const title = (job.title || "").toLowerCase();
                const company = (job.company || "").toLowerCase();
                const url = (job.url || "").toLowerCase();
                const loc = (job.location || "").toLowerCase();
                if (!title.includes(q) && !company.includes(q) && !url.includes(q) && !loc.includes(q)) {
                    return false;
                }
            }
            return true;
        });

        filtered.sort((a, b) => {
            switch (state.sortBy) {
                case "date-desc": {
                    const da = parseJobTimestamp(a);
                    const db = parseJobTimestamp(b);
                    return db - da; // Newest first
                }
                case "date-asc": {
                    const da = parseJobTimestamp(a);
                    const db = parseJobTimestamp(b);
                    return da - db; // Oldest first
                }
                case "score-desc": {
                    const sa = parseInt(a.match_score, 10) || 0;
                    const sb = parseInt(b.match_score, 10) || 0;
                    return sb - sa;
                }
                case "platform-asc":
                    return (a.source || "").localeCompare(b.source || "");
                case "company-asc":
                    return (a.company || "").localeCompare(b.company || "");
                default:
                    return 0;
            }
        });

        return filtered;
    }

    // Rendering Table
    function renderJobs() {
        const filtered = getFilteredJobs();
        const total = filtered.length;
        const pageItems = filtered.slice(0, state.displayedCount);

        let hint = "Master historical archive (all records preserved, 0-2 yrs, zero intern)";
        if (state.activeTab === "24h") hint = "Daily rolling window (posted ≤ 24 hours)";
        if (state.activeTab === "4h") hint = "Fresh postings (posted ≤ 3–4 hours)";
        if (state.activeTab === "2h") hint = "Ultra-fresh postings (uploaded ≤ 1–2 hours ago)";

        elements.resultsCounter.textContent = `Showing ${pageItems.length} of ${total} job${total === 1 ? "" : "s"}`;
        elements.resultsHint.textContent = hint;

        if (total === 0) {
            elements.jobsTableBody.innerHTML = `
                <tr>
                    <td colspan="8" class="empty-state">
                        No jobs match your current search, platform, or applicant filters in this view.
                    </td>
                </tr>
            `;
            elements.paginationFooter.classList.add("hidden");
            return;
        }

        const rows = pageItems.map(job => {
            const slug = getPlatformSlug(job.source);
            const domain = formatDomain(job.url);
            const postedDisplay = formatPostedDate(job.posted_at);
            const scoreBadge = getScoreBadge(job.match_score);

            let appsDisplay = '<span class="apps-pill low">&lt; 100</span>';
            if (job.applicants_display) {
                appsDisplay = `<span class="apps-pill">${job.applicants_display}</span>`;
            } else if (job.applicants && job.applicants !== "n/a") {
                appsDisplay = `<span class="apps-pill">${job.applicants} apps</span>`;
            }

            return `
                <tr>
                    <td class="col-source">
                        <span class="platform-tag ${slug}">${job.source || "Other"}</span>
                    </td>
                    <td class="col-title">
                        <span class="job-title-text">${job.title || "Untitled Role"}</span>
                        <span class="job-url-domain">${domain}</span>
                    </td>
                    <td class="col-company">
                        <span class="company-name">${job.company || "Unknown Company"}</span>
                    </td>
                    <td class="col-location">
                        <span class="location-text">${job.location || "Not stated"}</span>
                    </td>
                    <td class="col-posted">${postedDisplay}</td>
                    <td class="col-score">${scoreBadge}</td>
                    <td class="col-apps">${appsDisplay}</td>
                    <td class="col-action">
                        <a href="${job.url}" target="_blank" rel="noopener noreferrer" class="btn-apply" title="Open Job Posting">
                            Apply ↗
                        </a>
                    </td>
                </tr>
            `;
        }).join("");

        elements.jobsTableBody.innerHTML = rows;

        if (pageItems.length < total) {
            elements.paginationFooter.classList.remove("hidden");
        } else {
            elements.paginationFooter.classList.add("hidden");
        }
    }

    // Synchronization Handling
    async function startManualSync(mode = "1h") {
        if (state.isSyncing) return;

        setSyncingUI(true, mode);

        try {
            const res = await fetch("/api/sync", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ mode })
            });
            const data = await res.json();

            if (res.status === 409) {
                showToast("A sync task is already actively executing.");
            } else if (res.ok) {
                const applicantCap = mode === "1h" ? 30 : 100;
                showToast(`Sync started. All enabled sources, last ${mode === "1h" ? "1 hour" : "2 hours"} (< ${applicantCap} applicants when reported)...`);
                elements.syncDrawer.classList.remove("hidden");
            }
        } catch (err) {
            showToast("Failed to initiate sync: " + err.message);
            setSyncingUI(false);
        }
    }

    function setSyncingUI(running, mode = "1h") {
        state.isSyncing = running;
        elements.syncBtn.disabled = running;
        elements.sync2hBtn.disabled = running;
        elements.syncIcon.classList.toggle("spinning", running);
        elements.syncBtnLabel.textContent = running ? "Syncing..." : "Fetch < 1h / < 30 apps";
        elements.sync2hBtn.textContent = running ? "Syncing..." : "Fetch < 2h / < 100 apps";
        elements.syncIndicator.className = running ? "sync-indicator running" : "sync-indicator idle";
        elements.syncStatusText.textContent = running ? "Sync in progress" : "Idle";
        updateCountdown();
    }

    async function checkSyncStatus() {
        try {
            const res = await fetch("/api/sync/status");
            if (!res.ok) return;
            const data = await res.json();

            state.nextScheduledRun = data.next_scheduled_run || null;
            updateCountdown();

            renderSyncStatus(data);

            if (data.status === "running") {
                if (!state.isSyncing) {
                    setSyncingUI(true);
                }
            } else {
                if (state.isSyncing) {
                    setSyncingUI(false);
                    if (data.status === "completed") {
                        showToast(`Sync completed! Found ${data.new_jobs_found || 0} matching jobs.`);
                        fetchJobs(); // Automatically refresh listings
                    } else if (data.status === "failed") {
                        showToast(`Sync failed: ${data.error || "Unknown error"}`);
                    }
                }
                if (data.last_successful_sync) {
                    elements.lastSyncTime.textContent = `Last sync: ${formatTime(data.last_successful_sync)}`;
                }
            }
        } catch (err) {
            console.error("Error polling sync status:", err);
        }
    }

    function renderSyncStatus(statusData) {
        const plats = statusData.platforms || {};
        const chipHtml = Object.keys(plats).map(key => {
            const p = plats[key];
            const badgeClass = p.status || "pending";
            let badgeText = p.status;
            if (p.status === "zero_results") badgeText = "0 Matches";
            if (p.status === "success") badgeText = `${p.matched} Match${p.matched === 1 ? '' : 'es'}`;

            return `
                <div class="platform-chip ${p.status}">
                    <div class="chip-header">
                        <span class="chip-name">${key}</span>
                        <span class="chip-badge ${badgeClass}">${badgeText}</span>
                    </div>
                    <div class="chip-details">${p.message || ''}</div>
                </div>
            `;
        }).join("");
        elements.platformGrid.innerHTML = chipHtml;

        if (statusData.logs && statusData.logs.length > 0) {
            elements.terminalOutput.textContent = statusData.logs.join("\n");
            elements.terminalOutput.scrollTop = elements.terminalOutput.scrollHeight;
        }
    }

    // Event Listeners for Tabs
    if (elements.tabAll) {
        elements.tabAll.addEventListener("click", () => {
            elements.tabAll.classList.add("active");
            if (elements.tab24h) elements.tab24h.classList.remove("active");
            if (elements.tab4h) elements.tab4h.classList.remove("active");
            state.activeTab = "all";
            state.displayedCount = state.pageSize;
            populatePlatformFilter();
            renderJobs();
        });
    }

    if (elements.tab24h) {
        elements.tab24h.addEventListener("click", () => {
            elements.tab24h.classList.add("active");
            if (elements.tabAll) elements.tabAll.classList.remove("active");
            if (elements.tab4h) elements.tab4h.classList.remove("active");
            state.activeTab = "24h";
            state.displayedCount = state.pageSize;
            populatePlatformFilter();
            renderJobs();
        });
    }

    if (elements.tab4h) {
        elements.tab4h.addEventListener("click", () => {
            elements.tab4h.classList.add("active");
            if (elements.tabAll) elements.tabAll.classList.remove("active");
            if (elements.tab24h) elements.tab24h.classList.remove("active");
            state.activeTab = "4h";
            state.displayedCount = state.pageSize;
            populatePlatformFilter();
            renderJobs();
        });
    }

    elements.searchInput.addEventListener("input", (e) => {
        state.searchTerm = e.target.value;
        state.displayedCount = state.pageSize;
        elements.clearSearchBtn.classList.toggle("hidden", !state.searchTerm);
        renderJobs();
    });

    elements.clearSearchBtn.addEventListener("click", () => {
        elements.searchInput.value = "";
        state.searchTerm = "";
        elements.clearSearchBtn.classList.add("hidden");
        state.displayedCount = state.pageSize;
        renderJobs();
    });

    elements.platformFilter.addEventListener("change", (e) => {
        state.selectedPlatform = e.target.value;
        state.displayedCount = state.pageSize;
        renderJobs();
    });

    elements.sortBy.addEventListener("change", (e) => {
        state.sortBy = e.target.value;
        renderJobs();
    });

    elements.loadMoreBtn.addEventListener("click", () => {
        state.displayedCount += state.pageSize;
        renderJobs();
    });

    elements.syncBtn.addEventListener("click", () => startManualSync("1h"));
    elements.sync2hBtn.addEventListener("click", () => startManualSync("2h"));

    elements.toggleLogsBtn.addEventListener("click", () => {
        elements.syncDrawer.classList.toggle("hidden");
    });

    elements.closeDrawerBtn.addEventListener("click", () => {
        elements.syncDrawer.classList.add("hidden");
    });

    elements.clearLogsBtn.addEventListener("click", () => {
        elements.terminalOutput.textContent = "Logs cleared by user.";
    });

    // Main Init and Polling
    async function init() {
        await fetchJobs();
        await checkSyncStatus();

        // 1-second countdown ticker for next run
        setInterval(updateCountdown, 1000);

        // 3-second status check from backend
        setInterval(checkSyncStatus, 3000);
    }

    init();
})();
