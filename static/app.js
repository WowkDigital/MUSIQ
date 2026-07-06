// Configuration constants
const API_BASE = "";
const LIMIT = 12;

// Client state variables
let currentPage = 1;
let totalPhotos = 0;
let isScanning = false;
let statusInterval = null;

// DOM Elements
const directoryInput = document.getElementById("directory-input");
const btnBrowse = document.getElementById("btn-browse");
const btnAnalyze = document.getElementById("btn-analyze");
const scanStatusPanel = document.getElementById("scan-status-panel");
const scanStatusText = document.getElementById("scan-status-text");
const scanProgressPercentage = document.getElementById("scan-progress-percentage");
const scanProgressBar = document.getElementById("scan-progress-bar");
const scanProcessedCount = document.getElementById("scan-processed-count");
const scanDirectoryName = document.getElementById("scan-directory-name");
const scanErrorMsg = document.getElementById("scan-error-msg");
const btnCancelScan = document.getElementById("btn-cancel-scan");

// Dynamic filter sliders & value labels
const filters = {
    aesthetic: document.getElementById("filter-aesthetic"),
    sharpness: document.getElementById("filter-sharpness"),
    composition: document.getElementById("filter-composition"),
    exposure: document.getElementById("filter-exposure"),
    color: document.getElementById("filter-color")
};
const valLabels = {
    aesthetic: document.getElementById("val-aesthetic"),
    sharpness: document.getElementById("val-sharpness"),
    composition: document.getElementById("val-composition"),
    exposure: document.getElementById("val-exposure"),
    color: document.getElementById("val-color")
};
const btnResetFilters = document.getElementById("btn-reset-filters");

// Sorting inputs
const sortBy = document.getElementById("sort-by");
const sortOrder = document.getElementById("sort-order");

// Gallery structure
const galleryGrid = document.getElementById("gallery-grid");
const emptyState = document.getElementById("empty-state");
const loadingState = document.getElementById("loading-state");
const photoCount = document.getElementById("photo-count");

// Pagination selectors
const btnPrevPage = document.getElementById("btn-prev-page");
const btnNextPage = document.getElementById("btn-next-page");
const pageIndicator = document.getElementById("page-indicator");

// Lightbox modal elements
const lightboxModal = document.getElementById("lightbox-modal");
const lightboxOverlay = document.getElementById("lightbox-overlay");
const btnCloseLightbox = document.getElementById("btn-close-lightbox");
const lightboxImage = document.getElementById("lightbox-image");
const lightboxTitle = document.getElementById("lightbox-title");
const lightboxFilepath = document.getElementById("lightbox-filepath");

// Modal detail bars
const lbValAesthetic = document.getElementById("lb-val-aesthetic");
const lbBarAesthetic = document.getElementById("lb-bar-aesthetic");
const lbValSharpness = document.getElementById("lb-val-sharpness");
const lbBarSharpness = document.getElementById("lb-bar-sharpness");
const lbValComposition = document.getElementById("lb-val-composition");
const lbBarComposition = document.getElementById("lb-bar-composition");
const lbValExposure = document.getElementById("lb-val-exposure");
const lbBarExposure = document.getElementById("lb-bar-exposure");
const lbValColor = document.getElementById("lb-val-color");
const lbBarColor = document.getElementById("lb-bar-color");

// Initialize application listeners
function init() {
    // Browse action
    btnBrowse.addEventListener("click", handleBrowse);
    // Analyze action
    btnAnalyze.addEventListener("click", handleAnalyze);
    // Cancel action
    btnCancelScan.addEventListener("click", handleCancelScan);
    
    // Sliders input monitoring
    Object.keys(filters).forEach(key => {
        filters[key].addEventListener("input", (e) => {
            valLabels[key].textContent = parseFloat(e.target.value).toFixed(2);
            currentPage = 1; // Reset to page 1 on filter modification
            loadPhotos();
        });
    });

    // Reset filters action
    btnResetFilters.addEventListener("click", resetFilters);

    // Sorting parameters modification
    sortBy.addEventListener("change", () => { currentPage = 1; loadPhotos(); });
    sortOrder.addEventListener("change", () => { currentPage = 1; loadPhotos(); });

    // Pagination listeners
    btnPrevPage.addEventListener("click", () => {
        if (currentPage > 1) {
            currentPage--;
            loadPhotos();
        }
    });
    btnNextPage.addEventListener("click", () => {
        if (currentPage * LIMIT < totalPhotos) {
            currentPage++;
            loadPhotos();
        }
    });

    // Lightbox modal click controls
    btnCloseLightbox.addEventListener("click", closeLightbox);
    lightboxOverlay.addEventListener("click", closeLightbox);
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closeLightbox();
    });

    // Initial checks on startup
    checkActiveScanStatus();
    loadPhotos();
}

// Triggers native windows folder picker endpoint
async function handleBrowse() {
    try {
        btnBrowse.disabled = true;
        const response = await fetch(`${API_BASE}/api/pick-directory`);
        if (!response.ok) throw new Error("Could not launch directory selector");
        
        const data = await response.json();
        if (data.directory_path) {
            directoryInput.value = data.directory_path;
            btnAnalyze.disabled = false;
        }
    } catch (err) {
        console.error("Browse selection error:", err);
    } finally {
        btnBrowse.disabled = false;
    }
}

// Request FastAPI pipeline execution
async function handleAnalyze() {
    const dir = directoryInput.value;
    if (!dir) return;

    try {
        btnAnalyze.disabled = true;
        const response = await fetch(`${API_BASE}/api/analyze`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ directory_path: dir })
        });

        if (!response.ok) {
            const errData = await response.json();
            throw new Error(errData.detail || "Analysis request rejected");
        }

        // Show status panel and start status polling
        scanStatusPanel.classList.remove("hidden");
        scanErrorMsg.classList.add("hidden");
        startStatusPolling();
    } catch (err) {
        alert("Execution failed: " + err.message);
        btnAnalyze.disabled = false;
    }
}

// Request FastAPI cancellation of active scan
async function handleCancelScan() {
    try {
        btnCancelScan.disabled = true;
        btnCancelScan.textContent = "Cancelling...";
        const response = await fetch(`${API_BASE}/api/cancel-analysis`, {
            method: "POST"
        });
        if (!response.ok) {
            const errData = await response.json();
            throw new Error(errData.detail || "Cancellation request failed");
        }
    } catch (err) {
        alert("Could not cancel scan: " + err.message);
        btnCancelScan.disabled = false;
        btnCancelScan.textContent = "Cancel Analysis";
    }
}

// Periodically queries active scan status
function startStatusPolling() {
    if (statusInterval) clearInterval(statusInterval);
    isScanning = true;
    
    // Poll every 1 second
    statusInterval = setInterval(checkActiveScanStatus, 1000);
}

function stopStatusPolling() {
    if (statusInterval) {
        clearInterval(statusInterval);
        statusInterval = null;
    }
    isScanning = false;
    btnAnalyze.disabled = false;
}

// Queries scan status API and updates the UI components
async function checkActiveScanStatus() {
    try {
        const response = await fetch(`${API_BASE}/api/scan-status`);
        if (!response.ok) return;

        const state = await response.json();
        
        if (state.status === "idle") {
            scanStatusPanel.classList.add("hidden");
            stopStatusPolling();
            return;
        }

        // Display panel
        scanStatusPanel.classList.remove("hidden");
        
        const dirBasename = state.directory.split(/[/\\]/).pop();
        scanDirectoryName.textContent = dirBasename || "Folder";
        
        if (state.status === "processing") {
            btnAnalyze.disabled = true;
            scanStatusText.textContent = "Processing Features...";
            scanStatusText.className = "font-medium text-brand-indigo";
            
            const total = state.total || 0;
            const processed = state.processed || 0;
            const percent = total > 0 ? Math.round((processed / total) * 100) : 0;
            
            scanProgressPercentage.textContent = `${percent}%`;
            scanProgressBar.style.width = `${percent}%`;
            scanProcessedCount.textContent = `${processed} of ${total} files`;
            scanErrorMsg.classList.add("hidden");
            
            btnCancelScan.disabled = false;
            btnCancelScan.textContent = "Cancel Analysis";
            btnCancelScan.classList.remove("hidden");
        } else if (state.status === "completed") {
            scanStatusText.textContent = "Processing Completed";
            scanStatusText.className = "font-medium text-emerald-400";
            scanProgressPercentage.textContent = "100%";
            scanProgressBar.style.width = "100%";
            scanProcessedCount.textContent = `Indexed ${state.processed} files`;
            btnCancelScan.classList.add("hidden");
            
            stopStatusPolling();
            loadPhotos(); // Refresh grid views to include new indices
        } else if (state.status === "cancelled") {
            scanStatusText.textContent = "Analysis Cancelled";
            scanStatusText.className = "font-medium text-amber-500";
            scanProgressPercentage.textContent = "-";
            scanProgressBar.style.width = "0%";
            scanProcessedCount.textContent = "Processing aborted";
            btnCancelScan.classList.add("hidden");
            
            stopStatusPolling();
            loadPhotos();
        } else if (state.status === "failed") {
            scanStatusText.textContent = "Failed";
            scanStatusText.className = "font-medium text-rose-500";
            scanErrorMsg.textContent = state.error || "Unknown pipeline error.";
            scanErrorMsg.classList.remove("hidden");
            btnCancelScan.classList.add("hidden");
            
            stopStatusPolling();
        }
    } catch (err) {
        console.error("Scan polling failed:", err);
    }
}

// Queries dynamic database records via API
async function loadPhotos() {
    // Show loading skeleton and hide states
    loadingState.classList.remove("hidden");
    galleryGrid.classList.add("hidden");
    emptyState.classList.add("hidden");

    const offset = (currentPage - 1) * LIMIT;
    const params = new URLSearchParams({
        sort_by: sortBy.value,
        order: sortOrder.value,
        min_aesthetic: filters.aesthetic.value,
        min_sharpness: filters.sharpness.value,
        min_composition: filters.composition.value,
        min_exposure: filters.exposure.value,
        min_color: filters.color.value,
        limit: LIMIT,
        offset: offset
    });

    try {
        const response = await fetch(`${API_BASE}/api/photos?${params.toString()}`);
        if (!response.ok) throw new Error("Database fetch error");

        const data = await response.json();
        totalPhotos = data.total;
        
        renderPhotos(data.photos);
        updatePaginationUI();
    } catch (err) {
        console.error("Failed to load photo query:", err);
    } finally {
        loadingState.classList.add("hidden");
    }
}

// Render photo cards into the DOM
function renderPhotos(photos) {
    galleryGrid.innerHTML = "";
    photoCount.textContent = totalPhotos;

    if (!photos || photos.length === 0) {
        emptyState.classList.remove("hidden");
        galleryGrid.classList.add("hidden");
        return;
    }

    galleryGrid.classList.remove("hidden");
    
    photos.forEach(photo => {
        const filename = photo.file_path.split(/[/\\]/).pop();
        const score = parseFloat(photo.score_aesthetic).toFixed(2);
        
        // Construct target request URL passing file path
        const imageSrc = `${API_BASE}/api/photo?file_path=${encodeURIComponent(photo.file_path)}`;

        const card = document.createElement("div");
        card.className = "glass-panel rounded-xl overflow-hidden flex flex-col group glow-hover transition-all duration-300 cursor-pointer";
        
        card.innerHTML = `
            <div class="relative aspect-square bg-slate-950 overflow-hidden flex items-center justify-center">
                <img src="${imageSrc}" alt="${filename}" loading="lazy" class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500">
                <div class="absolute inset-0 bg-gradient-to-t from-slate-950/90 via-slate-950/20 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300 flex flex-col justify-end p-4">
                    <p class="text-[10px] text-slate-400 truncate">${photo.file_path}</p>
                </div>
                <!-- Aesthetic Badge -->
                <div class="absolute top-3 right-3 bg-slate-950/80 backdrop-blur-md border border-white/10 px-2 py-1 rounded-md text-[11px] font-bold text-brand-purple">
                    AESTHETIC ${score}
                </div>
            </div>
            <div class="p-4 space-y-2 flex-1 flex flex-col justify-between">
                <h4 class="text-xs font-semibold text-slate-200 truncate" title="${filename}">${filename}</h4>
                <div class="grid grid-cols-2 gap-x-2 gap-y-1 text-[10px] text-slate-400">
                    <div class="flex justify-between border-b border-slate-800/40 pb-0.5">
                        <span>Sharp</span>
                        <span class="text-slate-200 font-medium">${parseFloat(photo.attr_sharpness).toFixed(2)}</span>
                    </div>
                    <div class="flex justify-between border-b border-slate-800/40 pb-0.5">
                        <span>Comp</span>
                        <span class="text-slate-200 font-medium">${parseFloat(photo.attr_composition).toFixed(2)}</span>
                    </div>
                    <div class="flex justify-between">
                        <span>Exp</span>
                        <span class="text-slate-200 font-medium">${parseFloat(photo.attr_exposure).toFixed(2)}</span>
                    </div>
                    <div class="flex justify-between">
                        <span>Color</span>
                        <span class="text-slate-200 font-medium">${parseFloat(photo.attr_color).toFixed(2)}</span>
                    </div>
                </div>
            </div>
        `;

        card.addEventListener("click", () => openLightbox(photo));
        galleryGrid.appendChild(card);
    });
}

// Reset client filtering sliders
function resetFilters() {
    Object.keys(filters).forEach(key => {
        filters[key].value = 0.0;
        valLabels[key].textContent = "0.00";
    });
    currentPage = 1;
    loadPhotos();
}

// Page state calculations
function updatePaginationUI() {
    const maxPage = Math.max(1, Math.ceil(totalPhotos / LIMIT));
    pageIndicator.textContent = `Page ${currentPage} of ${maxPage}`;
    
    btnPrevPage.disabled = currentPage === 1;
    btnNextPage.disabled = currentPage >= maxPage;
}

// Lightbox implementation
function openLightbox(photo) {
    const filename = photo.file_path.split(/[/\\]/).pop();
    const imageSrc = `${API_BASE}/api/photo?file_path=${encodeURIComponent(photo.file_path)}`;

    lightboxImage.src = imageSrc;
    lightboxTitle.textContent = filename;
    lightboxFilepath.textContent = photo.file_path;

    // Fill scores
    setMetricValue("aesthetic", photo.score_aesthetic, true);
    setMetricValue("sharpness", photo.attr_sharpness);
    setMetricValue("composition", photo.attr_composition);
    setMetricValue("exposure", photo.attr_exposure);
    setMetricValue("color", photo.attr_color);

    lightboxModal.classList.remove("hidden");
    document.body.classList.add("overflow-hidden");
}

function setMetricValue(name, val, isAesthetic = false) {
    const rounded = parseFloat(val).toFixed(2);
    const percent = Math.round(val * 100);
    
    if (isAesthetic) {
        lbValAesthetic.textContent = rounded;
        lbBarAesthetic.style.width = `${percent}%`;
    } else {
        document.getElementById(`lb-val-${name}`).textContent = rounded;
        document.getElementById(`lb-bar-${name}`).style.width = `${percent}%`;
    }
}

function closeLightbox() {
    lightboxModal.classList.add("hidden");
    lightboxImage.src = ""; // Unload image frame
    document.body.classList.remove("overflow-hidden");
}

// Initialize on browser DOM ready
document.addEventListener("DOMContentLoaded", init);
