// Hugging Face Spaces (.hf.space) Automatic API & WebSocket Proxy Adapter
(function() {
  if (typeof window !== 'undefined' && window.location && window.location.hostname.endsWith('.hf.space')) {
    const origFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
      if (typeof input === 'string' && input.startsWith('/api/')) {
        input = '/gradio_api/gof/' + input.slice(5);
      }
      const token = localStorage.getItem('session_id');
      if (token) {
        init = init || {};
        init.headers = Object.assign({}, init.headers || {}, { 'X-Session-ID': token });
      }
      return origFetch(input, init);
    };
  }
})();

/**
 * Main Application Orchestrator
 * Handles WebSocket feed, UI state, Bookmap, Footprint, DOM Ladder, and Order Execution
 */

class App {
  constructor() {
    this.ws = null;
    this.currentView = 'bookmap'; // 'bookmap', 'footprint', 'split'
    this.activeDockTab = 'signals'; // 'signals', 'tape'
    
    // Trading state
    this.selectedLot = 0.01;
    this.latestSnapshot = null;

    // V14.0 & V16.0 Enhancements state
    this.audioEnabled = true;
    this._audioCtx = null;
    this.isPageHidden = false;
    this._lastBgRenderTime = 0;
    this._lastWhaleChimeTime = 0;
    this._lastIcebergChimeTime = 0;
    this._lastSweepChimeTime = 0;
    this._pingInterval = null;
    this.sessionStats = { realizedPnl: 0.0, winCount: 0, lossCount: 0, totalTrades: 0 };
    this.signalsList = [];
    this.signalFilter = 'all';
    // v152.0: Per-User App Signal Display Mode ('ALL' | 'A_PLUS' | 'AI_PRECISION' | 'SWING' | 'SNIPER') — controls Rekod Signal, Toasts, Audio & All 4 Charts!
    let savedAppSigMode = 'ALL';
    try {
      const m = localStorage.getItem('gringgo_app_signal_mode');
      if (m === 'SNIPER' || m === 'A_PLUS' || m === 'AI_PRECISION' || m === 'SWING' || m === 'ALL') savedAppSigMode = m;
    } catch (e) {}
    this.appSignalMode = savedAppSigMode;
    this.userAllowSignals = true;
    window.userAllowSignals = true;
    window.appSignalDisplayMode = savedAppSigMode;
    window.isAppSignalAllowed = (sig) => {
      if (window.userAllowSignals === false) return false;
      const mode = window.appSignalDisplayMode || 'ALL';
      if (mode === 'ALL') return true;
      if (!sig) return false;
      const tier = String(sig.module_tier || sig.moduleTier || '').toUpperCase();
      const t = String(sig.type || sig.badge || '').toUpperCase();
      const idStr = String(sig.id || '').toLowerCase();
      const isSwg = Boolean(sig.is_swing || sig.isSwing || tier === 'SWING_H4_H1' || tier === 'CTA_SQUEEZE_H1' || tier === 'WEEKLY_BREAKOUT_H1' || tier === 'PDH_PDL_BREAKOUT_H1' || tier === 'SND_RBR_DBD_H1' || tier === 'MARUBOZU_OB_H1' || tier === 'MA_FRACTAL_H1' || tier === 'MA_FRACTAL_H4' || tier === 'VP_ESCAPE_H1' || tier === 'VP_ESCAPE_H4' || tier === 'STOCH_EMA_H1' || idStr.startsWith('swg_') || idStr.startsWith('cta_') || idStr.startsWith('wkb_') || idStr.startsWith('pdh_') || idStr.startsWith('snd_') || idStr.startsWith('mob_') || idStr.startsWith('maf1_') || idStr.startsWith('maf4_') || idStr.startsWith('vpe1_') || idStr.startsWith('vpe4_') || idStr.startsWith('ste1_') || t.includes('[SWING') || t.includes('[CTA SQUEEZE') || t.includes('[WEEKLY PWH') || t.includes('[PDH/PDL') || t.includes('[SND RBR') || t.includes('[SND DBD') || t.includes('[MARUBOZU') || t.includes('[MA FRACTAL') || t.includes('[VP ESCAPE') || t.includes('[STOCH-EMA'));
      if (mode === 'SWING') {
        return isSwg;
      }
      if (mode === 'AI_PRECISION') {
        if (tier) return tier === 'AI_PRECISION_A+' || tier === 'AI_PRECISION_A' || tier === 'AI_PRECISION_SNR';
        return t.includes('AI PRECISION') || idStr.startsWith('aip_') || idStr.startsWith('aisnr_');
      }
      if (mode === 'SNIPER') {
        if (tier) return tier === 'SNIPER_S++' || tier === 'AI_PRECISION_A+' || tier === 'AI_PRECISION_SNR';
        return t.includes('SNIPER S++') || t.includes('AI PRECISION A+') || t.includes('AI PRECISION SNR') || idStr.startsWith('snp_') || idStr.startsWith('aip_') || idStr.startsWith('aisnr_');
      }
      if (isSwg) return true;
      if (tier) return ['SNIPER_S++', 'AI_PRECISION_A+', 'AI_PRECISION_A', 'AI_PRECISION_SNR', 'SWING_H4_H1', 'CTA_SQUEEZE_H1', 'WEEKLY_BREAKOUT_H1', 'PDH_PDL_BREAKOUT_H1', 'ASIAN_BOX_M30', 'ORB_9AM_MYT', 'SND_RBR_DBD_H1', 'MARUBOZU_OB_H1', 'MA_FRACTAL_H1', 'MA_FRACTAL_H4', 'VP_ESCAPE_H1', 'VP_ESCAPE_H4', 'STOCH_EMA_H1', 'SOP_GRINGGO_MTF', 'NY_SILVER_BULLET', 'DOJI_ORIGIN_A+', '5MOD_S+', 'KONFLUENS_A+', 'BOOKMAP_A+'].includes(tier);
      return t.includes('SNIPER S++') || t.includes('AI PRECISION') || t.includes('[SWING') || t.includes('[CTA SQUEEZE') || t.includes('[WEEKLY PWH') || t.includes('[PDH/PDL') || t.includes('[ASIAN BOX') || t.includes('[ORB 9 PAGI') || t.includes('[SND RBR') || t.includes('[SND DBD') || t.includes('[MARUBOZU') || t.includes('[MA FRACTAL') || t.includes('[VP ESCAPE') || t.includes('[STOCH-EMA') || t.includes('[SOP GRINGGO') || t.includes('[NY SILVER') || t.includes('[DOJI M15') || t.includes('5-MODUL') || t.includes('S+]') || t.includes('KONFLUENS A+') || t.includes('BOOKMAP ZON A+');
    };
    this._tfCandleCache = {};
    this._tfFetchController = null;
    this._tfSwitchSeq = 0;
    this._lastAutoSignalTime = 0;

    this.needsRedraw = true;
    this._lastInsightsHTML = "";
    this._lastTapeHTML = "";
    
    // Components
    this.bookmap = new BookmapRenderer('bookmapCanvas');
    this.footprint = new FootprintRenderer('footprintCanvas');
    this.domManager = new DOMManager('domLadder');
    this.isDockCollapsed = false;
    
    this._initElements();
    this._bindEvents();
    setTimeout(() => this.toggleBottomDock(true), 100);

    this._updateContextToolbar(this.currentView);
    this._updateRRPreview();
    this._connectWebSocket();
    this._startRenderLoop();

    // Hook footprint replay update callback
    if (this.footprint) {
      this.footprint.onReplayUpdate = () => this._updateReplayHUD();
    }
    // Restore user's locked timeframe from localStorage so it never resets to M1 on tab switch or refresh
    this.currentTimeframe = localStorage.getItem('gringgo_preferred_tf') || 'M1';
    this._lastTfSwitchTime = Date.now();
    document.querySelectorAll('.tf-btn').forEach(b => {
      if (b.dataset.tf === this.currentTimeframe) b.classList.add('active');
      else b.classList.remove('active');
    });
    const selTfMobInit = document.getElementById('selTfMobile');
    if (selTfMobInit) selTfMobInit.value = this.currentTimeframe;
    if (this.bookmap && this.bookmap.setTimeframe) this.bookmap.setTimeframe(this.currentTimeframe);
    if (this.footprint && this.footprint.setTimeframe) this.footprint.setTimeframe(this.currentTimeframe);

    // Pre-load historical candles for user's locked timeframe + v139.1 silent 1-shot all-TF prefetch bundle (<5ms switches!)
    this.loadHistoricalCandles(this.currentTimeframe);
    setTimeout(() => this._prefetchAllTimeframesBundle(false), 900);
    setInterval(() => {
      if (!this.isPageHidden) this._prefetchAllTimeframesBundle(false);
    }, 210000);
    // Initialize user authentication & admin status
    this.initAuthAndAdmin();

    // V14.0 Enhancements Init
    this._initSopDashboardControls();
        this._initAudioEngine();
    this._setupDomToggle();
    this._setupMobileTouchGestures();
    this._initSessionStats();
    this._setupLotCalculator();
    this._initSignalsTracker();
    this._setupDockResize();
    this._setupDomResize();
    this._setupMobileModuleDock();

    // 24/7 Always-On Visibility & Focus Listener: Immediately backfill 100% of server's 24/7 Bookmap, Cluster & Footprint history on tab wakeup!
    const syncFullServerHistoryOnWake = async () => {
      this.isPageHidden = false;
      this.needsRedraw = true;
      this._hfPollCount = 1; // Triggers initial=true on next HF poll cycle
      this.loadHistoricalCandles(this.currentTimeframe || 'M1');
      setTimeout(() => this._prefetchAllTimeframesBundle(true), 600);
      if (!window.location.hostname.endsWith('.hf.space') && (!this.ws || this.ws.readyState !== WebSocket.OPEN)) {
        this._connectWebSocket();
      }
      try {
        const snapRes = await fetch('/api/snapshot?initial=true');
        if (snapRes.ok) {
          const fullSnap = await snapRes.json();
          this._ingestSnapshotPayload(fullSnap);
        }
      } catch (e) {}
      window.dispatchEvent(new Event('resize'));
      if (this.latestSnapshot) {
        if (this.bookmap && (this.currentView === 'bookmap' || this.currentView === 'split')) {
          this.bookmap.render(this.latestSnapshot);
        }
        if (this.footprint && this.currentView !== 'bookmap') {
          this.footprint.render(this.latestSnapshot);
        }
      }
    };

    document.addEventListener('visibilitychange', () => {
      this.isPageHidden = document.hidden;
      if (!this.isPageHidden) {
        syncFullServerHistoryOnWake();
      }
    });
    window.addEventListener('focus', () => {
      const now = Date.now();
      if (!this._lastFocusBackfillTs || (now - this._lastFocusBackfillTs > 3000)) {
        this._lastFocusBackfillTs = now;
        syncFullServerHistoryOnWake();
      }
    });
  }

  _initElements() {
    this.elSymbol = document.getElementById('symbolTitle');
    this.elPrice = document.getElementById('symbolPrice');
    this.elSpread = document.getElementById('symbolSpread');
    this.elModeBadge = document.getElementById('modeBadge');
    this.elModeText = document.getElementById('modeText');
    
    this.elHdrCvd = document.getElementById('hdrCvdVal');
    this.elHdrVwap = document.getElementById('hdrVwapVal');
    this.elHdrDpoc = document.getElementById('hdrDpocVal');

    this.elAccEquity = document.getElementById('accEquity');
    this.elAccBalance = document.getElementById('accBalance');
    this.elAccProfit = document.getElementById('accProfit');
    
    this.btnBuyMarket = document.getElementById('btnBuyMarket');
    this.btnSellMarket = document.getElementById('btnSellMarket');
    this.inputLot = document.getElementById('inputLot');
    this.inputSL = document.getElementById('inputSL');
    this.inputTP = document.getElementById('inputTP');
    this.btnCloseAll = document.getElementById('btnCloseAll');
    this.btnBreakEven = document.getElementById('btnBreakEven');
    
    this.positionsTableBody = document.getElementById('positionsTableBody');
    this.tapeTableBody = document.getElementById('tapeTableBody');
    this.insightsList = document.getElementById('insightsList');
    this.btnToggleFeedSource = document.getElementById('btnToggleFeedSource');
    this.elTickCadence = document.getElementById('txtTickCadence');
    this.elTickClock = document.getElementById('txtTickClock');
    this.elTickLatency = document.getElementById('txtTickLatency');
    this.elTickVelocity = document.getElementById('txtTickVelocity');
    this.elActiveSession = document.getElementById('txtActiveSession');
    this.btnToggleSessionLevels = document.getElementById('btnToggleSessionLevels');
    this.btnToggleSVP = document.getElementById('btnToggleSVP');
    this.btnToggleIcebergs = document.getElementById('btnToggleIcebergs');
    this.btnToggleNewsShield = document.getElementById('btnToggleNewsShield');
    this.btnToggleDock = document.getElementById('btnToggleDock');
    
    this.bookmapCanvas = document.getElementById('bookmapCanvas');
    this.footprintCanvas = document.getElementById('footprintCanvas');
  }

  _bindEvents() {
    // View Switchers (Bookmap, Footprint, Split)
    document.querySelectorAll('.view-switchers .nav-btn').forEach(btn => {
      btn.addEventListener('click', (e) => {
        document.querySelectorAll('.view-switchers .nav-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        this.setView(btn.dataset.view);
      });
    });

    // v136.0 Unified Bottom Dock Tabs (Rekod Signal | ADMIN | NEWS — All docked inside #bottomDock, zero blocking popups!)
    document.querySelectorAll('.dock-tab[data-tab]').forEach(tab => {
      tab.addEventListener('click', () => {
        const targetTab = tab.dataset.tab;
        if (!targetTab) return;
        this.switchDockTab(targetTab, true);
      });
    });

    // Feature 6: Tape Min Lot Filter
    this.tapeMinLot = 0.0;
    document.querySelectorAll('.tape-filter-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.tape-filter-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        this.tapeMinLot = parseFloat(btn.dataset.minlot) || 0.0;
        if (this.latestSnapshot) {
          this._renderTape(this.latestSnapshot.trades || []);
        }
      });
    });

    if (this.btnToggleDock) {
      this.btnToggleDock.addEventListener('click', () => {
        this.toggleBottomDock(!this.isDockCollapsed);
      const btd = document.getElementById('btnToggleDock');
      if (btd) btd.textContent = this.isDockCollapsed ? '▲' : '▼';
      });
    }

    // Lot Size Presets
    document.querySelectorAll('.lot-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.lot-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        this.selectedLot = parseFloat(btn.dataset.lot);
        if (this.inputLot) this.inputLot.value = this.selectedLot;
        this._updateRRPreview();
      });
    });

    if (this.inputLot) {
      this.inputLot.addEventListener('input', (e) => {
        this.selectedLot = parseFloat(e.target.value) || 0.01;
        this._updateRRPreview();
      });
    }

    // Mode Toggle (MT5 Live vs Demo Simulator)
    if (this.elModeBadge) {
      this.elModeBadge.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/toggle_mode', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.simulation_mode ? 'Switched to Demo Simulator' : 'Switched to MT5 Live Terminal');
        } catch (err) {
          this.showToast('Error toggling mode: ' + err.message);
        }
      });
    }

    // Buy Market Execution
    if (this.btnBuyMarket) {
      this.btnBuyMarket.addEventListener('click', () => this.sendTrade('BUY'));
    }

    // Sell Market Execution
    if (this.btnSellMarket) {
      this.btnSellMarket.addEventListener('click', () => this.sendTrade('SELL'));
    }

    // Close All Positions
    if (this.btnCloseAll) {
      this.btnCloseAll.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/close_all', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.message);
        } catch (err) {
          this.showToast('Close error: ' + err.message);
        }
      });
    }

    // Break Even button (All positions)
    if (this.btnBreakEven) {
      this.btnBreakEven.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/breakeven_all', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.message || 'SL dipindahkan ke Breakeven');
        } catch (e) {
          this.showToast('Ralat Breakeven: ' + e.message);
        }
      });
    }

    if (this.btnToggleFeedSource) {
      this.btnToggleFeedSource.addEventListener('click', async () => {
        const cur = (this.latestSnapshot && this.latestSnapshot.feed_source) || 'swissquote';
        const next = cur === 'swissquote' ? 'mt5' : 'swissquote';
        try {
          const res = await fetch('/api/feed_source', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source: next })
          });
          const data = await res.json();
          this.showToast(data.message || `Sumber ditukar ke ${next.toUpperCase()}`);
        } catch (e) {
          this.showToast('Ralat tukar sumber: ' + e.message);
        }
      });
    }

    // Partial Close 50% (All positions)
    const btnPartial50 = document.getElementById('btnPartialClose50');
    if (btnPartial50) {
      btnPartial50.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/partial_close_all', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ticket: 0, ratio: 0.5 })
          });
          const data = await res.json();
          this.showToast(data.message || 'Semua posisi ditutup separuh (50%)');
        } catch (e) {
          this.showToast('Ralat Tutup Separuh: ' + e.message);
        }
      });
    }

    // Sound Toggle Button
    // Top Header [📡 ISYARAT [6]] Button
    const btnTopSig = document.getElementById('btnTopSignalsBadge');
    if (btnTopSig) {
      btnTopSig.addEventListener('click', () => this.openSignalsTab());
    }

    // Record Signal Button in Confluence Dashboard
    const btnDashRec = document.getElementById('btnDashRecordSignal');
    if (btnDashRec) {
      btnDashRec.addEventListener('click', () => {
        if (!this.latestSnapshot) return;
        const p = this.latestSnapshot.last_price || this.latestSnapshot.current_price || 0;
        const dir = (this.latestSnapshot.cvd >= 0) ? 'BUY' : 'SELL';
        this.addSignal({
          type: '🎯 Confluence Dashboard A+',
          direction: dir,
          entryPrice: p,
          slPips: 35,
          tpPips: 70
        });
        this.showToast('📡 Isyarat Confluence direkodkan ke Jurnal Menang/Kalah!');
      });
    }

    // Filter Buttons in Signals Tab
    document.querySelectorAll('.sig-filter-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.sig-filter-btn').forEach(b => {
          b.classList.remove('active');
          b.style.borderColor = '#1e293b';
        });
        btn.classList.add('active');
        btn.style.borderColor = '#38bdf8';
        this.signalFilter = btn.dataset.filter || 'all';
        this._renderSignalsUI();
      });
    });

    // Export Signals to CSV
    const btnExpSigCSV = document.getElementById('btnExportSignalsCSV');
    if (btnExpSigCSV) {
      btnExpSigCSV.addEventListener('click', () => this.exportSignalsToCSV());
    }

    // Clear Signals History & Reset to Zero
    const btnClrSig = document.getElementById('btnClearSignalsHistory');
    if (btnClrSig) {
      btnClrSig.addEventListener('click', async () => {
        if (confirm('Adakah anda pasti mahu memadamkan semua rekod isyarat dan menetapkan semula jurnal ke sifar (0)?')) {
          this._signalsResetTime = Date.now();
          this.signalsList = [];

          if (this.bookmap && this.bookmap._bmSignalsHistory) {
            this.bookmap._bmSignalsHistory = [];
          }
          if (this.footprint && this.footprint._emittedFpSignals) {
            this.footprint._emittedFpSignals.clear();
          }

          try {
            const resetRes = await fetch('/api/reset_signals', { method: 'POST' });
            if (resetRes && resetRes.ok) {
              const resetData = await resetRes.json();
              if (resetData && resetData.signals_reset_ts) {
                this._signalsResetTime = Math.floor(parseFloat(resetData.signals_reset_ts) * 1000);
              }
            }
          } catch (e) {
            console.warn('[Signals Reset] Ralat memanggil API backend:', e);
          }

          this._renderSignalsUI();
          this.showToast('🗑️ Semua rekod isyarat telah diset semula ke sifar di semua pelayan!');
        }
      });
    }

    const btnToggleSound = document.getElementById('btnToggleSound');
    if (btnToggleSound) {
      btnToggleSound.addEventListener('click', () => {
        if (this.bookmap && this.bookmap.toggleAudio) {
          const isEnabled = this.bookmap.toggleAudio();
          btnToggleSound.classList.toggle('active', isEnabled);
          btnToggleSound.innerHTML = isEnabled ? '🔊 Bunyi' : '🔇 Bisu';
          this.showToast(isEnabled ? 'Audio Whale & Zone diaktifkan' : 'Audio dimatikan');
        }
      });
    }

    // Screenshot Button (Universal across all 4 modules with HD Watermark)
    const btnScreenshot = document.getElementById('btnScreenshot');
    if (btnScreenshot) {
      btnScreenshot.addEventListener('click', () => {
        this.takeUniversalScreenshot();
      });
    }

    // Export Time & Sales Tape to CSV
    const btnExportCSV = document.getElementById('btnExportTapeCSV');
    if (btnExportCSV) {
      btnExportCSV.addEventListener('click', () => {
        this.exportTapeToCSV();
      });
    }

    // Reset Session Stats Button
    const btnResetStats = document.getElementById('btnResetSessionStats');
    if (btnResetStats) {
      btnResetStats.addEventListener('click', () => {
        this.sessionStats = { realizedPnl: 0.0, winCount: 0, lossCount: 0, totalTrades: 0 };
        try { sessionStorage.removeItem('gringgo_session_stats'); } catch (e) {}
        this._updateSessionStatsUI();
        this.showToast('⟲ Statistik Sesi Dagangan telah diset semula!');
      });
    }

    // Fullscreen Zen Mode Button
    const btnFullscreen = document.getElementById('btnFullscreen');
    if (btnFullscreen) {
      btnFullscreen.addEventListener('click', () => {
        const vp = document.getElementById('chartViewport');
        if (!document.fullscreenElement) {
          if (vp.requestFullscreen) vp.requestFullscreen();
          btnFullscreen.textContent = '✕ Keluar';
        } else {
          if (document.exitFullscreen) document.exitFullscreen();
          btnFullscreen.textContent = '⛶ Penuh';
        }
      });
    }
    document.addEventListener('fullscreenchange', () => {
      const btn = document.getElementById('btnFullscreen');
      if (btn) btn.textContent = document.fullscreenElement ? '✕ Keluar' : '⛶ Penuh';
    });

    // ClusterDelta Mode Selector (VOL, DELTA, VOLxDELTA, BIDxASK, IMB)
    const selClusterMode = document.getElementById('selClusterMode');
    if (selClusterMode) {
      selClusterMode.addEventListener('change', (e) => {
        if (this.footprint) {
          this.footprint.cdCellMode = e.target.value;
          this.footprint.cdBrickMode = e.target.value;
          if (this.latestSnapshot) {
            try { this.footprint.render(this.latestSnapshot); } catch (err) {}
          }
          this.showToast(`📊 Mod Bata Kluster: ${e.target.selectedOptions[0].text}`);
        }
      });
    }
    const btnClusterImbRay = document.getElementById('btnClusterImbRay');
    if (btnClusterImbRay) {
      btnClusterImbRay.addEventListener('click', () => {
        if (this.footprint) {
          this.footprint.cdShowImbRays = (this.footprint.cdShowImbRays === false);
          btnClusterImbRay.classList.toggle('active', this.footprint.cdShowImbRays !== false);
          if (this.latestSnapshot) {
            try { this.footprint.render(this.latestSnapshot); } catch (err) {}
          }
          this.showToast(this.footprint.cdShowImbRays !== false ? '⚡ Jalur Ray Stacked Imbalance & Absorption AKTIF' : '⚡ Jalur Ray disembunyikan');
        }
      });
    }
    // v125.0 World-Class Cluster Pro Controls (ATAS/Volfix Cluster Search Filter + ★POC Migration/nPOC Toggle)
    const selClusterFilter = document.getElementById('selClusterFilter');
    if (selClusterFilter) {
      selClusterFilter.addEventListener('change', (e) => {
        if (this.footprint) {
          this.footprint.cdClusterFilter = e.target.value;
          if (this.latestSnapshot) {
            try { this.footprint.render(this.latestSnapshot); } catch (err) {}
          }
          this.showToast(`🔍 Penapis Kluster: ${e.target.selectedOptions[0].text}`);
        }
      });
    }
    const btnClusterPoc = document.getElementById('btnClusterPoc');
    if (btnClusterPoc) {
      btnClusterPoc.addEventListener('click', () => {
        if (this.footprint) {
          this.footprint.cdShowPocMigration = (this.footprint.cdShowPocMigration === false);
          btnClusterPoc.classList.toggle('active', this.footprint.cdShowPocMigration !== false);
          if (this.latestSnapshot) {
            try { this.footprint.render(this.latestSnapshot); } catch (err) {}
          }
          this.showToast(this.footprint.cdShowPocMigration !== false ? '★ Aliran POC & Magnet nPOC Kluster AKTIF' : '★ Aliran POC disembunyikan');
        }
      });
    }
    const btnClusterBigTrades = document.getElementById('btnClusterBigTrades');
    if (btnClusterBigTrades) {
      btnClusterBigTrades.addEventListener('click', () => {
        if (this.footprint) {
          this.footprint.cdShowBigTrades = (this.footprint.cdShowBigTrades === false);
          btnClusterBigTrades.classList.toggle('active', this.footprint.cdShowBigTrades !== false);
          if (this.latestSnapshot) {
            try { this.footprint.render(this.latestSnapshot); } catch (err) {}
          }
          this.showToast(this.footprint.cdShowBigTrades !== false ? '🫧 Overlay Big Trades & Signal 4-Pillar AKTIF' : '🫧 Big Trades disembunyikan');
        }
      });
    }

    // ClusterDelta Jalur (20-50) Range Slider
    const sliderClusterJalur = document.getElementById('sliderClusterJalur');
    const lblClusterJalur = document.getElementById('lblClusterJalur');
    if (sliderClusterJalur) {
      sliderClusterJalur.addEventListener('input', (e) => {
        const jalur = Math.max(20, Math.min(50, parseInt(e.target.value, 10) || 30));
        if (lblClusterJalur) {
          const modeTag = jalur <= 24 ? 'Mikro' : (jalur <= 35 ? 'Std' : 'Makro');
          lblClusterJalur.textContent = `${jalur} (${modeTag})`;
        }
        if (this.footprint && this.footprint.setJalurCount) {
          this.footprint.setJalurCount(jalur);
        }
      });
    }

    // Bubble Zoom Sensitivity Slider
    const sliderBubbleZoom = document.getElementById('sliderBubbleZoom');
    if (sliderBubbleZoom) {
      sliderBubbleZoom.addEventListener('input', (e) => {
        const zoom = parseFloat(e.target.value) || 1.0;
        if (this.bookmap && this.bookmap.setBubbleZoom) {
          this.bookmap.setBubbleZoom(zoom);
        }
      });
    }

    // Whale Tier Category Selector (Noise, Normal Whale, Major Institutional, Mega Shark)
    const selWhaleCategory = document.getElementById('selWhaleCategory');
    if (selWhaleCategory) {
      // 1. Restore saved preference or default to 'noise' (🫧 Semua Aktiviti Real ≥0.05 oz)
      const savedTier = localStorage.getItem('gringgo_whale_category_v140') || 'noise';
      selWhaleCategory.value = savedTier;
      if (this.bookmap && this.bookmap.setBubbleCategory) {
        this.bookmap.setBubbleCategory(savedTier);
      }

      // 2. Change handler with immediate sync and redraw
      selWhaleCategory.addEventListener('change', (e) => {
        const tier = e.target.value;
        localStorage.setItem('gringgo_whale_category_v140', tier);
        if (this.bookmap && this.bookmap.setBubbleCategory) {
          this.bookmap.setBubbleCategory(tier);
          this.needsRedraw = true;
          if (this.latestSnapshot) {
            this.bookmap.render(this.latestSnapshot);
          }
        }
        const toastMsg = tier === 'noise' ? '🫧 Aktiviti Real: Semua Transaksi (≥0.05 oz)'
          : (tier === 'smart' ? '🐟 Aktiviti Real: Smart Flow / Scalping (≥0.25 oz)'
          : (tier === 'normal' ? '🦈 Aktiviti Real: Transaksi Besar (≥1.0 oz)'
          : (tier === 'major' ? '🏦 Aktiviti Real: Institusi / Whale (≥3.0 oz)'
          : (tier === 'mega' ? '👑 Aktiviti Real: Mega Print / Extreme (≥8.0 oz)' : '🚫 Buih: Sembunyi Buih (Heatmap Sahaja)'))));
        this.showToast(toastMsg);
      });
    }

    // Voice AI Toggle Button
    const btnToggleVoice = document.getElementById('btnToggleVoice');
    if (btnToggleVoice) {
      btnToggleVoice.addEventListener('click', () => {
        if (this.bookmap && this.bookmap.toggleVoice) {
          const isVoiceOn = this.bookmap.toggleVoice();
          btnToggleVoice.classList.toggle('active', isVoiceOn);
          btnToggleVoice.innerHTML = isVoiceOn ? '🎙️ Suara AI: ON' : '🎙️ Suara AI';
          this.showToast(isVoiceOn ? 'Makluman Suara AI diaktifkan' : 'Makluman Suara AI dimatikan');
        }
      });
    }

    // Help & Order Flow Dictionary Slide-Over Drawer
    const btnHelpGuide = document.getElementById('btnHelpGuide');
    const btnCloseHelp = document.getElementById('btnCloseHelp');
    const helpModal = document.getElementById('helpModal');
    if (btnHelpGuide && helpModal) {
      btnHelpGuide.addEventListener('click', () => {
        const isShown = helpModal.style.display === 'flex';
        helpModal.style.display = isShown ? 'none' : 'flex';
      });
    }
    if (btnCloseHelp && helpModal) {
      btnCloseHelp.addEventListener('click', () => {
        helpModal.style.display = 'none';
      });
    }

    // Risk % Auto-Lot Presets (0.5%, 1.0%, 2.0%, 3.0%)
    document.querySelectorAll('.risk-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.risk-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.lot-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        this._calculateRiskLot(parseFloat(btn.dataset.risk));
      });
    });

    if (this.inputSL) {
      this.inputSL.addEventListener('input', () => {
        const activeRiskBtn = document.querySelector('.risk-btn.active');
        if (activeRiskBtn) {
          this._calculateRiskLot(parseFloat(activeRiskBtn.dataset.risk));
        }
        this._updateRRPreview();
      });
    }

    if (this.inputTP) {
      this.inputTP.addEventListener('input', () => {
        this._updateRRPreview();
      });
    }

    // Fast Execution & Prop-Firm Risk Presets
    document.querySelectorAll('.risk-preset-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.risk-preset-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const risk = btn.dataset.risk;
        const pf = this.latestSnapshot && this.latestSnapshot.prop_firm_shield;
        const lots = (pf && pf.recommended_lots && pf.recommended_lots[`${risk}%`]) || (parseFloat(risk) * 0.1);
        const fastInput = document.getElementById('inputFastLot');
        if (fastInput) fastInput.value = lots.toFixed(2);
        this.selectedLot = lots;
        if (this.inputLot) this.inputLot.value = lots.toFixed(2);
        this.showToast(`Auto-Lot Prop-Firm (${risk}%): ${lots.toFixed(2)} Lot`);
      });
    });

    const btnFastBuy = document.getElementById('btnFastBuy');
    const btnFastSell = document.getElementById('btnFastSell');
    const btnFastBE = document.getElementById('btnFastBE');
    const btnFastCloseAll = document.getElementById('btnFastCloseAll');
    const inputFastLot = document.getElementById('inputFastLot');

    if (btnFastBuy) {
      btnFastBuy.addEventListener('click', () => {
        const lot = parseFloat(inputFastLot ? inputFastLot.value : 0.05) || 0.05;
        this.sendTrade('BUY', lot);
      });
    }
    if (btnFastSell) {
      btnFastSell.addEventListener('click', () => {
        const lot = parseFloat(inputFastLot ? inputFastLot.value : 0.05) || 0.05;
        this.sendTrade('SELL', lot);
      });
    }
    if (btnFastBE) {
      btnFastBE.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/breakeven_all', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.message || 'Semua SL dipindahkan ke Breakeven');
        } catch (e) {
          this.showToast('Ralat BE: ' + e.message);
        }
      });
    }
    if (btnFastCloseAll) {
      btnFastCloseAll.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/close_all', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.message || 'Semua posisi ditutup');
        } catch (e) {
          this.showToast('Ralat Tutup: ' + e.message);
        }
      });
    }

    const propFirmBadge = document.getElementById('propFirmBadge');
    if (propFirmBadge) {
      propFirmBadge.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/prop_shield/toggle', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.message);
        } catch (e) {
          this.showToast('Ralat Prop-Shield: ' + e.message);
        }
      });
    }

    // Zoom & Centering Controls
    const btnZoomIn = document.getElementById('btnZoomIn');
    const btnZoomOut = document.getElementById('btnZoomOut');
    const btnZoomReset = document.getElementById('btnZoomReset');
    if (btnZoomIn) {
      btnZoomIn.addEventListener('click', () => {
        this.footprint.zoomIn();
        if (this.bookmap && this.bookmap.zoomIn) this.bookmap.zoomIn();
      });
    }
    if (btnZoomOut) {
      btnZoomOut.addEventListener('click', () => {
        this.footprint.zoomOut();
        if (this.bookmap && this.bookmap.zoomOut) this.bookmap.zoomOut();
      });
    }
    if (btnZoomReset) {
      btnZoomReset.addEventListener('click', () => {
        this.footprint.resetZoom();
        if (this.bookmap && this.bookmap.resetZoom) this.bookmap.resetZoom();
        this.showToast('🎯 Carta dipusatkan semula ke harga & masa semasa');
      });
    }

    // Canvas Interactive Drawing Tools (Horizontal Ray, Trendline, Clear)
    const btnDrawRay = document.getElementById('btnDrawRay');
    const btnDrawTrend = document.getElementById('btnDrawTrend');
    const btnClearDrawings = document.getElementById('btnClearDrawings');
    this.drawingMode = null; // 'ray' | 'trend' | null
    this._trendStart = null;

    if (btnDrawRay) {
      btnDrawRay.addEventListener('click', () => {
        this.drawingMode = this.drawingMode === 'ray' ? null : 'ray';
        btnDrawRay.classList.toggle('active', this.drawingMode === 'ray');
        if (btnDrawTrend) btnDrawTrend.classList.remove('active');
        this._trendStart = null;
        this.showToast(this.drawingMode === 'ray' ? '📏 Mod Ray Aktif: Klik paras harga pada carta' : 'Mod Ray dimatikan');
      });
    }

    if (btnDrawTrend) {
      btnDrawTrend.addEventListener('click', () => {
        this.drawingMode = this.drawingMode === 'trend' ? null : 'trend';
        btnDrawTrend.classList.toggle('active', this.drawingMode === 'trend');
        if (btnDrawRay) btnDrawRay.classList.remove('active');
        this._trendStart = null;
        this.showToast(this.drawingMode === 'trend' ? '📐 Mod Trendline Aktif: Klik 2 titik pada carta' : 'Mod Trendline dimatikan');
      });
    }

    if (btnClearDrawings) {
      btnClearDrawings.addEventListener('click', () => {
        if (this.bookmap && this.bookmap.clearDrawings) this.bookmap.clearDrawings();
        if (this.footprint && this.footprint.clearDrawings) this.footprint.clearDrawings();
        this.drawingMode = null;
        this._trendStart = null;
        if (btnDrawRay) btnDrawRay.classList.remove('active');
        if (btnDrawTrend) btnDrawTrend.classList.remove('active');
        this.showToast('🗑️ Semua lukisan manual telah dipadam');
      });
    }

    // Keyboard ArrowLeft / ArrowRight / ArrowUp / ArrowDown / Home for instant 2D panning on all chart modules
    window.addEventListener('keydown', (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes((e.target && e.target.tagName) || '')) return;
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        if (this.bookmap && this.bookmap.panHorizontal) this.bookmap.panHorizontal(-1);
        if (this.footprint && this.footprint.panHorizontal) this.footprint.panHorizontal(-1);
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        if (this.bookmap && this.bookmap.panHorizontal) this.bookmap.panHorizontal(1);
        if (this.footprint && this.footprint.panHorizontal) this.footprint.panHorizontal(1);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (this.bookmap && this.bookmap.panVertical) this.bookmap.panVertical(1);
        if (this.footprint && this.footprint.panVertical) this.footprint.panVertical(1);
      } else if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (this.bookmap && this.bookmap.panVertical) this.bookmap.panVertical(-1);
        if (this.footprint && this.footprint.panVertical) this.footprint.panVertical(-1);
      } else if (e.key === 'Home' || e.key === '0') {
        if (this.bookmap && this.bookmap.centerVertical) this.bookmap.centerVertical();
        if (this.footprint && this.footprint.centerVertical) this.footprint.centerVertical();
      } else if (e.key === 'd' || e.key === 'D') {
        const btnNewsModal = document.getElementById('btnOpenNewsSignalModal');
    const modalNews = document.getElementById('newsSignalModal');
    const btnCloseNews = document.getElementById('btnCloseNewsModal');
    if (btnNewsModal && modalNews) {
      btnNewsModal.addEventListener('click', () => {
        const isShown = modalNews.style.display === 'flex';
        modalNews.style.display = isShown ? 'none' : 'flex';
      });
    }
    if (btnCloseNews && modalNews) {
      btnCloseNews.addEventListener('click', () => {
        modalNews.style.display = 'none';
      });
    }
    const btnNewsBuy = document.getElementById('btnNewsModalBuy');
    const btnNewsSell = document.getElementById('btnNewsModalSell');
    if (btnNewsBuy) btnNewsBuy.addEventListener('click', () => {
      const b = document.getElementById('btnFastBuy');
      if (b) b.click();
    });
    if (btnNewsSell) btnNewsSell.addEventListener('click', () => {
      const s = document.getElementById('btnFastSell');
      if (s) s.click();
    });

    const btnDash = document.getElementById('btnOpenConfluenceDash');
        if (btnDash) btnDash.click();
      } else if (e.key === 'b' || e.key === 'B') {
        e.preventDefault();
        const btnFastBuy = document.getElementById('btnFastBuy');
        if (btnFastBuy) {
          btnFastBuy.classList.add('btn-press-flash');
          setTimeout(() => btnFastBuy.classList.remove('btn-press-flash'), 200);
          btnFastBuy.click();
        }
      } else if (e.key === 's' || e.key === 'S') {
        e.preventDefault();
        const btnFastSell = document.getElementById('btnFastSell');
        if (btnFastSell) {
          btnFastSell.classList.add('btn-press-flash');
          setTimeout(() => btnFastSell.classList.remove('btn-press-flash'), 200);
          btnFastSell.click();
        }
      } else if (e.code === 'Space') {
        e.preventDefault();
        const btnFastBE = document.getElementById('btnFastBE');
        if (btnFastBE) {
          btnFastBE.classList.add('btn-press-flash');
          setTimeout(() => btnFastBE.classList.remove('btn-press-flash'), 200);
          btnFastBE.click();
        }
      } else if (e.key === 'x' || e.key === 'X') {
        e.preventDefault();
        const btnFastCloseAll = document.getElementById('btnFastCloseAll');
        if (btnFastCloseAll) {
          btnFastCloseAll.classList.add('btn-press-flash');
          setTimeout(() => btnFastCloseAll.classList.remove('btn-press-flash'), 200);
          btnFastCloseAll.click();
        }
      }
    });

    // Toggle Zon Ramai Buyer & Seller
    // Toggle Smart Auto Trendline (Across All Chart Modules)
    const btnToggleAutoTL = document.getElementById('btnToggleAutoTrendline');
    if (btnToggleAutoTL) {
      btnToggleAutoTL.addEventListener('click', () => {
        let isShown = true;
        if (this.bookmap && this.bookmap.toggleAutoTrendline) {
          isShown = this.bookmap.toggleAutoTrendline();
        }
        if (this.footprint && this.footprint.toggleAutoTrendline) {
          isShown = this.footprint.toggleAutoTrendline();
        }
        btnToggleAutoTL.classList.toggle('active', isShown);
        this.showToast(isShown ? '📐 Smart Auto Trendline (Support & Resistance) diaktifkan' : '📐 Auto Trendline disembunyikan');
        this.needsRedraw = true;
        if (this.latestSnapshot) {
          if (this.bookmap && this.currentView === 'bookmap') this.bookmap.render(this.latestSnapshot || this.bookmap._latestSnapshot);
          if (this.footprint && this.currentView !== 'bookmap') this.footprint.render(this.latestSnapshot);
        }
      });
    }

    const btnToggleZones = document.getElementById('btnToggleZones');
    if (btnToggleZones) {
      btnToggleZones.addEventListener('click', () => {
        if (this.bookmap && this.bookmap.toggleVolumeZones) {
          const isShown = this.bookmap.toggleVolumeZones();
          btnToggleZones.classList.toggle('active', isShown);
          this.showToast(isShown ? 'Zon Ramai Buyer & Seller dipaparkan' : 'Tanda Zon disembunyikan');
        }
      });
    }

    // Toggle Session High/Low Levels & Sweep Detector (Asian, London, NY, PDH, PDL)
    if (this.btnToggleSessionLevels) {
      this.btnToggleSessionLevels.addEventListener('click', () => {
        let isShown = true;
        if (this.bookmap && this.bookmap.toggleSessionLevels) {
          isShown = this.bookmap.toggleSessionLevels();
        }
        if (this.footprint && this.footprint.toggleSessionLevels) {
          this.footprint.toggleSessionLevels();
        }
        this.btnToggleSessionLevels.classList.toggle('active', isShown);
        this.showToast(isShown ? 'Garisan SNR HTF (1D, H4, H1, M30, M15) & Sesi diaktifkan' : 'Garisan SNR & Sesi disembunyikan');
      });
    }

    // Toggle Composite Session Volume Profile (SVP: dPOC, VAH/VAL 70%, LVN)
    if (this.btnToggleSVP) {
      this.btnToggleSVP.addEventListener('click', () => {
        let isShown = true;
        if (this.bookmap && this.bookmap.toggleSVP) {
          isShown = this.bookmap.toggleSVP();
        }
        if (this.footprint && this.footprint.toggleSVP) {
          this.footprint.toggleSVP();
        }
        this.btnToggleSVP.classList.toggle('active', isShown);
        this.showToast(isShown ? '📊 Composite Session Volume Profile (dPOC, VAH/VAL, LVN) diaktifkan' : 'SVP Sesi disembunyikan');
      });
    }

    // Toggle Real-Time Iceberg & Absorption Detector
    if (this.btnToggleIcebergs) {
      this.btnToggleIcebergs.addEventListener('click', () => {
        let isShown = true;
        if (this.bookmap && this.bookmap.toggleIcebergs) {
          isShown = this.bookmap.toggleIcebergs();
        }
        if (this.footprint && this.footprint.toggleIcebergs) {
          this.footprint.toggleIcebergs();
        }
        this.btnToggleIcebergs.classList.toggle('active', isShown);
        this.showToast(isShown ? '🧊 Pengesan Pesanan Iceberg & Absorption diaktifkan' : 'Penanda Iceberg disembunyikan');
      });
    }

    // Toggle USD High-Impact News & Volatility Shield
    if (this.btnToggleNewsShield) {
      this.btnToggleNewsShield.addEventListener('click', async () => {
        try {
          const res = await fetch('/api/news_filter/toggle', { method: 'POST' });
          const data = await res.json();
          this.showToast(data.message || 'Status Pelindung Berita dikemas kini');
        } catch (e) {
          this.showToast('Ralat Pelindung Berita: ' + e.message);
        }
      });
    }

    // Step Selector (Auto, $0.25, $0.50, $1.00, $2.00)
    document.querySelectorAll('.step-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.step-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        if (btn.dataset.step === 'auto') {
          this.footprint.setClusterStep(0.25, false);
          this.showToast('Footprint diubah ke mod blok AUTO');
        } else {
          const step = parseFloat(btn.dataset.step) || 0.25;
          this.footprint.setClusterStep(step, true);
          this.showToast(`Footprint diubah ke blok $${step.toFixed(2)}`);
        }
      });
    });

    // Footprint View Mode Selector (Candlestick | ClusterDelta | Bid x Ask | Delta Profile | Volume Profile)
    document.querySelectorAll('.fp-mode-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.fp-mode-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const mode = btn.dataset.mode;
        if (this.footprint && this.footprint.setViewMode) {
          this.footprint.setViewMode(mode);
          const clusterWrap = document.getElementById('clusterJalurWrap');
          if (clusterWrap) clusterWrap.style.display = (mode !== 'candlestick') ? 'inline-flex' : 'none';
          if (mode === 'candlestick' && this.currentView !== 'candlestick') {
            document.querySelectorAll('.view-switchers .nav-btn').forEach(b => {
              b.classList.toggle('active', b.dataset.view === 'candlestick');
            });
            this.setView('candlestick');
          }
          const labels = {
            'candlestick': '🕯️ Mod Carta Candlestick Biasa + EMA 9/21/50 + Signal Orderflow',
            'clusterdelta': 'Mod ClusterDelta Orderflow (Bata Volum + Jadual Atas + Profil Kanan)',
            'bid_ask': 'Mod Footprint: Bid x Ask (Dual Lajur)',
            'delta': 'Mod Footprint: Profil Delta Net (Histogram)',
            'volume': 'Mod Footprint: Profil Volum (Kepadatan)'
          };
          this.showToast(labels[mode] || `Mod Carta: ${mode}`);
        }
      });
    });

    // Context-Aware Multi-Technique Dropdown Selector (Clean & Uncluttered)
    const selTech = document.getElementById('selectCsTechnique');
    if (selTech) {
      selTech.addEventListener('change', () => {
        const mode = selTech.value;
        if (this.footprint && this.footprint.setTechniqueMode) {
          this.footprint.setTechniqueMode(mode);
          this.showToast(`Teknik Dipilih: ${selTech.options[selTech.selectedIndex].text}`);
        }
      });
    }

    // Button Buka SOP Lengkap 5 Teknik
    const btnCsSop = document.getElementById('btnCsSopGuide');
    if (btnCsSop) {
      btnCsSop.addEventListener('click', () => {
        const helpModal = document.getElementById('helpModal');
        if (helpModal) {
          helpModal.style.display = 'flex';
          const sopSec = document.getElementById('sopSectionHelp');
          if (sopSec) {
            setTimeout(() => { sopSec.scrollIntoView({ behavior: 'smooth' }); }, 50);
          }
        }
      });
    }

    // Quad-Confluence Signal Dashboard Drawer Wiring
    const btnOpenDash = document.getElementById('btnOpenConfluenceDash');
    const btnCloseDash = document.getElementById('btnCloseConfluenceDash');
    const confluenceDashModal = document.getElementById('confluenceDashModal');
    if (btnOpenDash && confluenceDashModal) {
      btnOpenDash.addEventListener('click', () => {
        const isShown = confluenceDashModal.style.display === 'flex';
        confluenceDashModal.style.display = isShown ? 'none' : 'flex';
        if (!isShown && this.latestSnapshot) {
          this._updateConfluenceDashboard(this.latestSnapshot);
        }
      });
    }
    if (btnCloseDash && confluenceDashModal) {
      btnCloseDash.addEventListener('click', () => {
        confluenceDashModal.style.display = 'none';
      });
    }

    // Dashboard Minimize / Expand toggle
    const btnMinDash = document.getElementById('btnMinimizeDash');
    const dashBody = document.getElementById('dashBodyContainer');
    if (btnMinDash && dashBody) {
      btnMinDash.addEventListener('click', () => {
        const isCollapsed = dashBody.style.display === 'none';
        dashBody.style.display = isCollapsed ? 'flex' : 'none';
        btnMinDash.textContent = isCollapsed ? '➖' : '➕';
        btnMinDash.title = isCollapsed ? 'Kecilkan' : 'Besarkan';
      });
    }

    // Dashboard Quick Actions: Copy Plan, Buy, Sell, BE
    const btnDashCopy = document.getElementById('btnDashCopyPlan');
    if (btnDashCopy) {
      btnDashCopy.addEventListener('click', () => {
        const entry = document.getElementById('dashValEntry')?.textContent || '';
        const sl = document.getElementById('dashValSL')?.textContent || '';
        const tp1 = document.getElementById('dashValTP1')?.textContent || '';
        const tp2 = document.getElementById('dashValTP2')?.textContent || '';
        const textToCopy = `⭐ ISYARAT XAUUSD (QUAD-CONFLUENCE A+)\nEntry: ${entry}\nSL: ${sl}\nTP1: ${tp1}\nTP2: ${tp2}\nSOP: 4-Modul Sepakat (Bookmap + Cluster + Footprint + Candle)`;
        navigator.clipboard.writeText(textToCopy).then(() => {
          this.showToast('📋 Pelan Isyarat A+ berjaya disalin ke clipboard!');
        }).catch(() => {
          this.showToast('Gagal menyalin pelan');
        });
      });
    }
    const btnDashBuy = document.getElementById('btnDashExecuteBuy');
    if (btnDashBuy) {
      btnDashBuy.addEventListener('click', () => {
        this.sendTrade('BUY');
      });
    }
    const btnDashSell = document.getElementById('btnDashExecuteSell');
    if (btnDashSell) {
      btnDashSell.addEventListener('click', () => {
        this.sendTrade('SELL');
      });
    }
    const btnDashBE = document.getElementById('btnDashBreakEven');
    if (btnDashBE && this.btnBreakEven) {
      btnDashBE.addEventListener('click', () => {
        this.btnBreakEven.click();
      });
    }

    // Toggle Value Area 70% (VAH & VAL)
    const btnToggleVA = document.getElementById('btnToggleVA');
    if (btnToggleVA) {
      btnToggleVA.addEventListener('click', () => {
        if (this.footprint && this.footprint.toggleValueArea) {
          const isShown = this.footprint.toggleValueArea();
          btnToggleVA.classList.toggle('active', isShown);
          this.showToast(isShown ? 'Kawasan Nilai 70% (VAH/VAL) diaktifkan' : 'Kawasan Nilai 70% disembunyikan');
        }
      });
    }

    // Toggle Stacked Imbalances 3x
    const btnToggleStackedImb = document.getElementById('btnToggleStackedImb');
    if (btnToggleStackedImb) {
      btnToggleStackedImb.addEventListener('click', () => {
        if (this.footprint && this.footprint.toggleStackedImbalances) {
          const isShown = this.footprint.toggleStackedImbalances();
          btnToggleStackedImb.classList.toggle('active', isShown);
          this.showToast(isShown ? 'Ketidakseimbangan Bertingkat (Stacked Imb) diaktifkan' : 'Stacked Imb disembunyikan');
        }
      });
    }

    // v124.0 World-Class Footprint Pro Controls (Imbalance Ratio 200/300/400%, Naked POC Rays, 5-Row Stats Table)
    const selFpImbRatio = document.getElementById('selFpImbRatio');
    if (selFpImbRatio) {
      selFpImbRatio.addEventListener('change', (e) => {
        if (this.footprint && this.footprint.setImbalanceRatio) {
          const r = this.footprint.setImbalanceRatio(e.target.value);
          this.showToast(`Nisbah Imbalance Footprint ditukar kepada ${Math.round(r * 100)}%`);
          if (this.latestSnapshot) this.footprint.render(this.latestSnapshot);
        }
      });
    }
    const btnToggleNakedPoc = document.getElementById('btnToggleNakedPoc');
    if (btnToggleNakedPoc) {
      btnToggleNakedPoc.addEventListener('click', () => {
        if (this.footprint && this.footprint.toggleNakedPoc) {
          const isShown = this.footprint.toggleNakedPoc();
          btnToggleNakedPoc.classList.toggle('active', isShown);
          this.showToast(isShown ? 'Garisan Magnet Naked POC (★nPOC) diaktifkan' : 'Naked POC (★nPOC) disembunyikan');
          if (this.latestSnapshot) this.footprint.render(this.latestSnapshot);
        }
      });
    }
    const btnToggleFpStats = document.getElementById('btnToggleFpStats');
    if (btnToggleFpStats) {
      btnToggleFpStats.addEventListener('click', () => {
        if (this.footprint && this.footprint.toggleFpStats) {
          const isShown = this.footprint.toggleFpStats();
          btnToggleFpStats.classList.toggle('active', isShown);
          this.showToast(isShown ? 'Jadual Statistik 5-Baris Institusi (VOL/Δ/Δ%/M-M/CVD) diaktifkan' : 'Jadual 5-Baris dipadatkan');
          if (this.latestSnapshot) this.footprint.render(this.latestSnapshot);
        }
      });
    }

    // v131.0 + v133.4: 6 Context-Aware 1-Click Layer Switches for Lilin [4] (saved in localStorage!)
    const lilinLayerCfg = [
      { id: 'btnCsToggleRbr', prop: 'csShowRbr',         label: 'Zon MTF H1/H4 RBR & DBD' },
      { id: 'btnCsToggleFvg', prop: 'csShowFvg',         label: 'Zon MTF H1/H4 FVG Halus' },
      { id: 'btnCsToggleBo',  prop: 'csShowBreakout',    label: 'Zon Breakout-Retest H1/H4/H8' },
      { id: 'btnCsToggleLiq', prop: 'csShowSweeps',      label: 'Liquidity Pools & Sweeps' },
      { id: 'btnCsToggleTl',  prop: 'showAutoTrendline', label: 'Auto Trendline Halus' },
      { id: 'btnCsTogglePat', prop: 'csShowPatterns',    label: 'Corak Lilin Jepun Institusi (Semua TF M1–D1)' },
      { id: 'btnCsToggleChartPat', prop: 'csShowChartPatterns', label: 'Corak Struktur M / W / QM / H&S (H1/H4/D1)' },
    ];
    let savedLilinLayers = {};
    try { savedLilinLayers = JSON.parse(localStorage.getItem('gringgo_lilin_layers') || '{}') || {}; } catch (e) {}
    for (const cfg of lilinLayerCfg) {
      const btnEl = document.getElementById(cfg.id);
      if (typeof savedLilinLayers[cfg.prop] === 'boolean' && this.footprint) {
        this.footprint[cfg.prop] = savedLilinLayers[cfg.prop];
      }
      if (btnEl) {
        const curVal = this.footprint ? (this.footprint[cfg.prop] !== false) : true;
        btnEl.classList.toggle('active', curVal);
        btnEl.addEventListener('click', () => {
          if (!this.footprint) return;
          const nextVal = !(this.footprint[cfg.prop] !== false);
          this.footprint[cfg.prop] = nextVal;
          btnEl.classList.toggle('active', nextVal);
          try {
            const st = JSON.parse(localStorage.getItem('gringgo_lilin_layers') || '{}') || {};
            st[cfg.prop] = nextVal;
            localStorage.setItem('gringgo_lilin_layers', JSON.stringify(st));
          } catch (e) {}
          this.showToast(`${cfg.label}: ${nextVal ? 'AKTIF' : 'DISEMBUNYIKAN'}`);
          if (this.latestSnapshot) this.footprint.render(this.latestSnapshot);
        });
      }
    }

    // v154.0: 1-Click ON/OFF Compact AI Precision Live HUD Bar below Lilin [4] Chart (persisted in localStorage!)
    this.csShowAiHud = (typeof savedLilinLayers.csShowAiHud === 'boolean') ? savedLilinLayers.csShowAiHud : true;
    const syncCsAiHudVisibility = (triggerResize = true) => {
      const btnHud = document.getElementById('btnCsToggleAiHud');
      const hudBar = document.getElementById('csAiPrecisionBar');
      if (btnHud) btnHud.classList.toggle('active', !!this.csShowAiHud);
      if (hudBar) {
        // v187.0 Pure Candlestick Mode: hide AI HUD below Lilin chart (pure candlesticks only)
        hudBar.style.display = 'none';
      }
      if (triggerResize) {
        requestAnimationFrame(() => {
          window.dispatchEvent(new Event('resize'));
          if (this.latestSnapshot && this.currentView === 'candlestick' && this.footprint) {
            this.footprint.render(this.latestSnapshot);
          }
        });
      }
    };
    this._syncCsAiHudVisibility = syncCsAiHudVisibility;
    const toggleCsAiHud = (forceVal = null) => {
      this.csShowAiHud = (typeof forceVal === 'boolean') ? forceVal : !this.csShowAiHud;
      try {
        const st = JSON.parse(localStorage.getItem('gringgo_lilin_layers') || '{}') || {};
        st.csShowAiHud = this.csShowAiHud;
        localStorage.setItem('gringgo_lilin_layers', JSON.stringify(st));
      } catch (e) {}
      syncCsAiHudVisibility(true);
      if (this.csShowAiHud && this.latestSnapshot) {
        const ppNow = this.latestSnapshot.precision_panel || null;
        if (ppNow) this._renderCandleAiHud(this.latestSnapshot, ppNow);
      }
      this.showToast(`🧠 Bar AI Precision Bawah Lilin: ${this.csShowAiHud ? 'ON (DIPAPARKAN)' : 'OFF (DISEMBUNYIKAN)'}`);
    };
    const btnHudTop = document.getElementById('btnCsToggleAiHud');
    if (btnHudTop) btnHudTop.addEventListener('click', () => toggleCsAiHud());
    const btnHudClose = document.getElementById('btnCloseCsAiHud');
    if (btnHudClose) btnHudClose.addEventListener('click', () => toggleCsAiHud(false));
    syncCsAiHudVisibility(false);

    // Mobile Dropdown Timeframe Selector (<=768px) -> delegates to 1-click button handler
    const selTfMobile = document.getElementById('selTfMobile');
    if (selTfMobile) {
      selTfMobile.addEventListener('change', (e) => {
        const targetTf = e.target.value;
        const matchBtn = document.querySelector(`.tf-btn[data-tf="${targetTf}"]`);
        if (matchBtn) matchBtn.click();
      });
    }

    // Timeframe Selector (M1, M5, M15, M30, H1, H4, D1)
    document.querySelectorAll('.tf-btn').forEach(btn => {
      btn.addEventListener('click', async () => {
        document.querySelectorAll('.tf-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const tf = btn.dataset.tf;
        const selMob = document.getElementById('selTfMobile');
        if (selMob && selMob.value !== tf) selMob.value = tf;
        this.currentTimeframe = tf;
        this._lastTfSwitchTime = Date.now();
        try { localStorage.setItem('gringgo_preferred_tf', tf); } catch (e) {}
        
        // Update Bookmap & Footprint local view
        if (this.bookmap && this.bookmap.setTimeframe) {
          this.bookmap.setTimeframe(tf);
        }
        if (this.footprint && this.footprint.setTimeframe) {
          this.footprint.setTimeframe(tf);
        }
        
        // v128.0 + v139.1: Load device-isolated candles via Turbo Zero-Wait cache (single render inside applyCandles — zero double-render!)
        try {
          this.showToast(`Timeframe peranti: ${tf}`);
          await this.loadHistoricalCandles(tf);
        } catch (e) {
          console.error('[TF Error]', e);
        }
      });
    });

    // Wire Replay / Backtesting Player Controls
    // Wire User Profile & Admin SaaS Management
    const btnOpenAdmin = document.getElementById('btnOpenAdminModal');
    if (btnOpenAdmin) {
      btnOpenAdmin.addEventListener('click', () => this.openAdminModal());
    }
    // v136.0: btnAdminDock & btnNewsDock now handled natively via .dock-tab[data-tab] -> switchDockTab()
    const btnRefreshNews = document.getElementById('btnRefreshNews');
    if (btnRefreshNews) {
      btnRefreshNews.addEventListener('click', () => this.fetchMacroNews(true));
    }
    // v136.2 Pre-News 5-Minute Alert Popup Controls
    const btnTestNewsPopup = document.getElementById('btnTestNewsPopup');
    if (btnTestNewsPopup) {
      btnTestNewsPopup.addEventListener('click', () => {
        if (this._latestMacroNews) {
          this.showPreNewsAlertPopup(this._latestMacroNews, true);
        } else {
          this.fetchMacroNews(false).then(() => {
            if (this._latestMacroNews) this.showPreNewsAlertPopup(this._latestMacroNews, true);
          });
        }
      });
    }
    const btnClosePreNewsPop = document.getElementById('btnClosePreNewsPop');
    if (btnClosePreNewsPop) btnClosePreNewsPop.addEventListener('click', () => this.dismissPreNewsAlertPopup());
    const btnPreNewsDismiss = document.getElementById('btnPreNewsDismiss');
    if (btnPreNewsDismiss) btnPreNewsDismiss.addEventListener('click', () => this.dismissPreNewsAlertPopup());
    const btnPreNewsOpenTab = document.getElementById('btnPreNewsOpenTab');
    if (btnPreNewsOpenTab) {
      btnPreNewsOpenTab.addEventListener('click', () => {
        this.dismissPreNewsAlertPopup();
        this.switchDockTab('news', true);
        const calcBody = document.getElementById('newsCalcBody');
        const toggleBtn = document.getElementById('btnToggleNewsCalc');
        if (calcBody && calcBody.style.display === 'none') {
          calcBody.style.display = 'block';
          if (toggleBtn) toggleBtn.textContent = '▾ Lipat';
        }
        const inp = document.getElementById('inpNewsActual');
        if (inp) setTimeout(() => inp.focus(), 120);
      });
    }
    const btnCalcNewsActual = document.getElementById('btnCalcNewsActual');
    if (btnCalcNewsActual) {
      btnCalcNewsActual.addEventListener('click', () => this.evaluateActualCalculator());
    }
    const inpNewsActual = document.getElementById('inpNewsActual');
    if (inpNewsActual) {
      inpNewsActual.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          this.evaluateActualCalculator();
        }
      });
    }
    const selNewsCalcEvent = document.getElementById('selNewsCalcEvent');
    if (selNewsCalcEvent) {
      selNewsCalcEvent.addEventListener('change', () => {
        const inp = document.getElementById('inpNewsActual');
        if (inp && inp.value.trim()) this.evaluateActualCalculator();
      });
    }
    // v135.0 Collapsible Calculator, 1-Click What-If Scenarios & Filter Tabs
    const btnToggleNewsCalc = document.getElementById('btnToggleNewsCalc');
    if (btnToggleNewsCalc) {
      btnToggleNewsCalc.addEventListener('click', () => {
        const body = document.getElementById('newsCalcBody');
        if (!body) return;
        const hidden = body.style.display === 'none';
        this._newsCalcUserToggled = true;
        body.style.display = hidden ? 'block' : 'none';
        btnToggleNewsCalc.textContent = hidden ? '▾ Lipat' : '▸ Buka Kalkulator';
      });
    }
    const btnSimLower = document.getElementById('btnSimLower');
    if (btnSimLower) btnSimLower.addEventListener('click', () => this.simulateActualScenario('LOWER'));
    const btnSimEqual = document.getElementById('btnSimEqual');
    if (btnSimEqual) btnSimEqual.addEventListener('click', () => this.simulateActualScenario('EQUAL'));
    const btnSimHigher = document.getElementById('btnSimHigher');
    if (btnSimHigher) btnSimHigher.addEventListener('click', () => this.simulateActualScenario('HIGHER'));

    const btnTabUp = document.getElementById('btnNewsTabUpcoming');
    if (btnTabUp) btnTabUp.addEventListener('click', () => this._setNewsFilterTab('UPCOMING'));
    const btnTabDone = document.getElementById('btnNewsTabDone');
    if (btnTabDone) btnTabDone.addEventListener('click', () => this._setNewsFilterTab('DONE'));
    const btnTabAll = document.getElementById('btnNewsTabAll');
    if (btnTabAll) btnTabAll.addEventListener('click', () => this._setNewsFilterTab('ALL'));
    // Keyboard Shortcut 'A' for Admin Modal, 'Escape' closes News/Admin Modal
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        this.closeNewsModal();
        return;
      }
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes((e.target && e.target.tagName) || '')) return;
      if (e.key === 'a' || e.key === 'A') {
        if (this.currentUser && this.currentUser.role === 'admin') {
          this.openAdminModal();
        }
      }
    });
    const btnCloseAdmin = document.getElementById('btnCloseAdminModal');
    if (btnCloseAdmin) {
      btnCloseAdmin.addEventListener('click', () => this.closeAdminModal());
    }
    const btnRefreshUsers = document.getElementById('btnRefreshUsers');
    if (btnRefreshUsers) {
      btnRefreshUsers.addEventListener('click', () => this.loadAdminUsers());
    }
    const btnLogoutTop = document.getElementById('btnLogoutTop');
    if (btnLogoutTop) {
      btnLogoutTop.addEventListener('click', () => this.logout());
    }
    const btnLogoutDock = document.getElementById('btnLogoutDock');
    if (btnLogoutDock) {
      btnLogoutDock.addEventListener('click', () => this.logout());
    }
    const btnLogoutModal = document.getElementById('btnLogoutModal');
    if (btnLogoutModal) {
      btnLogoutModal.addEventListener('click', () => this.logout());
    }
        // Restore Backup JSON file handler
    const fileRestore = document.getElementById('fileRestoreBackup');
    if (fileRestore) {
      fileRestore.addEventListener('change', async (e) => {
        const file = e.target.files && e.target.files[0];
        if (!file) return;
        const txtStatus = document.getElementById('txtRestoreStatus');
        if (txtStatus) txtStatus.textContent = 'Memproses fail sandaran...';
        try {
          const text = await file.text();
          const parsed = JSON.parse(text);
          const users = parsed.users || (Array.isArray(parsed) ? parsed : []);
          if (users.length === 0) {
            alert('Fail JSON tidak mengandungi data pengguna yang sah.');
            if (txtStatus) txtStatus.textContent = '';
            return;
          }
          const res = await fetch('/api/admin/restore', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ users })
          });
          const resData = await res.json();
          if (res.ok) {
            alert(`✅ ${resData.message}`);
            if (txtStatus) txtStatus.textContent = `✅ ${resData.count} akaun dipulihkan!`;
            this.loadAdminUsers();
          } else {
            alert(`❌ ${resData.detail || resData.message}`);
            if (txtStatus) txtStatus.textContent = '❌ Gagal memulihkan fail.';
          }
        } catch (err) {
          alert(`❌ Ralat membaca fail JSON: ${err.message}`);
          if (txtStatus) txtStatus.textContent = '❌ Ralat membaca fail.';
        }
      });
    }
    const formCreateUser = document.getElementById('formCreateUser');
    if (formCreateUser) {
      formCreateUser.addEventListener('submit', (e) => this.handleCreateUser(e));
    }
    const btnCopyReceipt = document.getElementById('btnCopyReceipt');
    if (btnCopyReceipt) {
      btnCopyReceipt.addEventListener('click', () => {
        const txt = document.getElementById('receiptText');
        if (txt) {
          navigator.clipboard.writeText(txt.value).then(() => {
            this.showToast('📋 Mesej WhatsApp berjaya disalin ke clipboard!');
          });
        }
      });
    }

    const btnToggleReplay = document.getElementById('btnToggleReplay');
    if (btnToggleReplay) {
      btnToggleReplay.addEventListener('click', () => this.toggleReplayMode());
    }
    const btnPlayPause = document.getElementById('btnReplayPlayPause');
    if (btnPlayPause) {
      btnPlayPause.addEventListener('click', () => {
        if (this.footprint) this.footprint.toggleReplayPlay();
      });
    }
    const btnStepBack = document.getElementById('btnReplayStepBack');
    if (btnStepBack) {
      btnStepBack.addEventListener('click', () => {
        if (this.footprint) this.footprint.replayStepBack(1);
      });
    }
    const btnStepForward = document.getElementById('btnReplayStepForward');
    if (btnStepForward) {
      btnStepForward.addEventListener('click', () => {
        if (this.footprint) this.footprint.replayStepForward(1);
      });
    }
    const btnReplayStart = document.getElementById('btnReplayStart');
    if (btnReplayStart) {
      btnReplayStart.addEventListener('click', () => {
        if (this.footprint) this.footprint.replayJumpTo(20);
      });
    }
    const replayScrubber = document.getElementById('replayScrubber');
    if (replayScrubber) {
      replayScrubber.addEventListener('input', (e) => {
        if (this.footprint) this.footprint.replayJumpTo(parseInt(e.target.value));
      });
    }
    const selectSpeed = document.getElementById('selectReplaySpeed');
    if (selectSpeed) {
      selectSpeed.addEventListener('change', (e) => {
        if (this.footprint) {
          this.footprint.replaySpeed = parseFloat(e.target.value) || 5;
          if (this.footprint.replayPlaying) this.footprint.replayPlay();
        }
      });
    }
    const btnReplayBuy = document.getElementById('btnReplayBuy');
    if (btnReplayBuy) {
      btnReplayBuy.addEventListener('click', () => {
        if (this.footprint) {
          const t = this.footprint.executeReplayTrade('BUY', this.selectedLot || 0.01);
          if (t) this.showToast(`⚡ Backtest BUY @ $${t.entryPrice.toFixed(2)} (SL: $${t.sl.toFixed(2)}, TP: $${t.tp.toFixed(2)})`);
        }
      });
    }
    const btnReplaySell = document.getElementById('btnReplaySell');
    if (btnReplaySell) {
      btnReplaySell.addEventListener('click', () => {
        if (this.footprint) {
          const t = this.footprint.executeReplayTrade('SELL', this.selectedLot || 0.01);
          if (t) this.showToast(`⚡ Backtest SELL @ $${t.entryPrice.toFixed(2)} (SL: $${t.sl.toFixed(2)}, TP: $${t.tp.toFixed(2)})`);
        }
      });
    }
    const btnReplayExit = document.getElementById('btnReplayExit');
    if (btnReplayExit) {
      btnReplayExit.addEventListener('click', () => this.exitReplayMode());
    }

    // Institutional Global Hotkeys (B, S, Space, X, 1-5, R for Replay)
    window.addEventListener('keydown', (e) => {
      const tag = (e.target && e.target.tagName) ? e.target.tagName.toLowerCase() : '';
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.target.isContentEditable) {
        return;
      }

      // 6: Open Signal Win/Loss Tracker Tab
      if (e.key === '6' || e.code === 'Digit6') {
        e.preventDefault();
        this.openSignalsTab();
        return;
      }

      // R: Toggle Replay Mode
      if (e.code === 'KeyR') {
        e.preventDefault();
        this.toggleReplayMode();
        return;
      }

      // In Replay Mode: Space = Play/Pause, Right/Left = Step Forward/Back
      if (this.footprint && this.footprint.isReplayMode) {
        if (e.code === 'Space') {
          e.preventDefault();
          this.footprint.toggleReplayPlay();
          return;
        }
        if (e.code === 'ArrowRight') {
          e.preventDefault();
          this.footprint.replayStepForward(1);
          return;
        }
        if (e.code === 'ArrowLeft') {
          e.preventDefault();
          this.footprint.replayStepBack(1);
          return;
        }
      }


      // 1-5 View Switching
      if (e.key === '1') { e.preventDefault(); this.setView('bookmap'); this.showToast('Mod Paparan: Bookmap Heatmap (Kekunci [1])'); return; }
      if (e.key === '2') { e.preventDefault(); this.setView('clusterdelta'); this.showToast('Mod Paparan: ClusterDelta (Kekunci [2])'); return; }
      if (e.key === '3') { e.preventDefault(); this.setView('footprint'); this.showToast('Mod Paparan: Footprint (Kekunci [3])'); return; }
      if (e.key === '4') { e.preventDefault(); this.setView('candlestick'); this.showToast('Mod Paparan: Carta Candle (Kekunci [4])'); return; }
      if (e.key === '5') { e.preventDefault(); this.setView('bookmap'); this.showToast('Mod Paparan: Split View (Kekunci [5])'); return; }

      // B: Quick Buy Market
      if (e.code === 'KeyB') {
        e.preventDefault();
        const btnFastBuy = document.getElementById('btnFastBuy');
        if (btnFastBuy) {
          btnFastBuy.classList.add('active');
          setTimeout(() => btnFastBuy.classList.remove('active'), 200);
          btnFastBuy.click();
        }
        return;
      }

      // S: Quick Sell Market
      if (e.code === 'KeyS') {
        e.preventDefault();
        const btnFastSell = document.getElementById('btnFastSell');
        if (btnFastSell) {
          btnFastSell.classList.add('active');
          setTimeout(() => btnFastSell.classList.remove('active'), 200);
          btnFastSell.click();
        }
        return;
      }

      // Spacebar: Breakeven All
      if (e.code === 'Space') {
        e.preventDefault();
        const btnFastBE = document.getElementById('btnFastBE');
        if (btnFastBE) {
          btnFastBE.classList.add('active');
          setTimeout(() => btnFastBE.classList.remove('active'), 200);
          btnFastBE.click();
        }
        return;
      }

      // X: Close All
      if (e.code === 'KeyX') {
        e.preventDefault();
        const btnFastCloseAll = document.getElementById('btnFastCloseAll');
        if (btnFastCloseAll) {
          btnFastCloseAll.classList.add('active');
          setTimeout(() => btnFastCloseAll.classList.remove('active'), 200);
          btnFastCloseAll.click();
        }
        return;
      }
    });
    // Sleek Indicator Layers Dropdown Toggle
    const btnLayersDropdown = document.getElementById('btnLayersDropdown');
    const layersDropdownMenu = document.getElementById('layersDropdownMenu');
    if (btnLayersDropdown && layersDropdownMenu) {
      btnLayersDropdown.addEventListener('click', (e) => {
        e.stopPropagation();
        const isOpen = layersDropdownMenu.style.display === 'flex';
        layersDropdownMenu.style.display = isOpen ? 'none' : 'flex';
        btnLayersDropdown.classList.toggle('active', !isOpen);
      });
      document.addEventListener('click', (e) => {
        if (!layersDropdownMenu.contains(e.target) && e.target !== btnLayersDropdown) {
          layersDropdownMenu.style.display = 'none';
          btnLayersDropdown.classList.remove('active');
        }
      });
    }
  }




  _handleCanvasClickForDrawing(cx, cy, targetCanvas) {
    if (!this.drawingMode) return false;
    let price = null;
    if (targetCanvas === this.bookmapCanvas && this.bookmap && this.bookmap.yToPrice) {
      price = this.bookmap.yToPrice(cy);
    } else if (this.footprint && this.footprint.yToPrice) {
      price = this.footprint.yToPrice(cy);
    }
    if (!price || isNaN(price)) return false;

    if (this.drawingMode === 'ray') {
      const rayObj = { type: 'ray', price: Math.round(price * 100) / 100, color: '#f59e0b' };
      if (this.bookmap && this.bookmap.addDrawing) this.bookmap.addDrawing(rayObj);
      if (this.footprint && this.footprint.addDrawing) this.footprint.addDrawing(rayObj);
      this.showToast(`📏 Horizontal Ray ditambah pada $${rayObj.price.toFixed(2)}`);
      this.drawingMode = null;
      if (document.getElementById('btnDrawRay')) document.getElementById('btnDrawRay').classList.remove('active');
      return true;
    } else if (this.drawingMode === 'trend') {
      const barTime = (this.footprint && this.footprint.xToCandleTime) ? this.footprint.xToCandleTime(cx) : null;
      if (!this._trendStart) {
        this._trendStart = { x: cx, y: cy, price: Math.round(price * 100) / 100, time: barTime };
        this.showToast(`Titik 1 dipilih @ $${this._trendStart.price.toFixed(2)}. Klik titik 2.`);
      } else {
        const trendObj = {
          type: 'trend',
          p1: this._trendStart,
          p2: { x: cx, y: cy, price: Math.round(price * 100) / 100, time: barTime },
          tf: this.currentTimeframe || 'H1',
          color: '#38bdf8'
        };
        if (this.bookmap && this.bookmap.addDrawing) this.bookmap.addDrawing(trendObj);
        if (this.footprint && this.footprint.addDrawing) this.footprint.addDrawing(trendObj);
        this.showToast(`📐 Trendline disimpan kekal ($${this._trendStart.price.toFixed(2)} → $${trendObj.p2.price.toFixed(2)})`);
        this._trendStart = null;
        this.drawingMode = null;
        if (document.getElementById('btnDrawTrend')) document.getElementById('btnDrawTrend').classList.remove('active');
      }
      return true;
    }
    return false;
  }

  async handleDOMClick(side, price) {
    const lotInput = document.getElementById('inputFastLot');
    const lot = parseFloat(lotInput ? lotInput.value : 0.05) || 0.05;
    const isBuy = side.toUpperCase() === 'BUY';
    const actionLabel = isBuy ? 'BUY LIMIT' : 'SELL LIMIT';

    this.showToast(`🎯 ${actionLabel} @ $${price.toFixed(2)} (${lot.toFixed(2)} Lots) ditempah ke enjin!`);
    try {
      const res = await fetch('/api/trade', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: isBuy ? 'buy' : 'sell',
          volume: lot,
          sl_pips: 40,
          tp_pips: 80
        })
      });
      const data = await res.json();
      if (data.status === 'success') {
        this.showToast(`✅ ${data.message}`);
      }
    } catch (err) {
      this.showToast(`❌ Ralat tempahan: ${err.message}`);
    }
  }




  _updateContextToolbar(view) {
    const fpTools = document.getElementById('fpSpecificTools');
    const csTools = document.getElementById('csSpecificTools');
    const clusterWrap = document.getElementById('clusterJalurWrap');
    const bookmapWrap = document.getElementById('bookmapBubbleWrap');
    const whaleWrap = document.getElementById('bookmapWhaleCategoryWrap');
    const csTechBar = document.getElementById('csTechniquesBar');

    const tvBar = document.getElementById('tvIndicatorsBar');
    if (tvBar && view !== 'candlestick') tvBar.style.display = 'none';
    // v187.0 Pure Candlestick Mode: hide all Lilin overlay toggle buttons (#csSpecificTools)
    if (csTools) csTools.style.display = 'none';
    if (typeof this._redrawUniversalOverlay === 'function') this._redrawUniversalOverlay();
    if (typeof this._syncCsAiHudVisibility === 'function') this._syncCsAiHudVisibility(true);
    if (view === 'bookmap') {
      if (fpTools) fpTools.style.display = 'none';
      if (clusterWrap) clusterWrap.style.display = 'none';
      const clusterModeWrap = document.getElementById('clusterModeWrap');
      if (clusterModeWrap) clusterModeWrap.style.display = 'none';
      if (bookmapWrap) bookmapWrap.style.display = 'inline-flex';
      if (whaleWrap) whaleWrap.style.display = 'inline-flex';
      if (csTechBar) csTechBar.style.display = 'none';
    } else if (view === 'clusterdelta') {
      if (fpTools) fpTools.style.display = 'none';
      if (clusterWrap) clusterWrap.style.display = 'inline-flex';
      const clusterModeWrap = document.getElementById('clusterModeWrap');
      if (clusterModeWrap) clusterModeWrap.style.display = 'inline-flex';
      if (bookmapWrap) bookmapWrap.style.display = 'none';
      if (whaleWrap) whaleWrap.style.display = 'none';
      if (csTechBar) csTechBar.style.display = 'none';
    } else if (view === 'footprint') {
      if (fpTools) fpTools.style.display = 'inline-flex';
      if (clusterWrap) clusterWrap.style.display = 'none';
      const clusterModeWrap = document.getElementById('clusterModeWrap');
      if (clusterModeWrap) clusterModeWrap.style.display = 'none';
      if (bookmapWrap) bookmapWrap.style.display = 'none';
      if (whaleWrap) whaleWrap.style.display = 'none';
      if (csTechBar) csTechBar.style.display = 'none';

    } else if (view === 'candlestick') {
      if (fpTools) fpTools.style.display = 'none';
      if (clusterWrap) clusterWrap.style.display = 'none';
      const clusterModeWrap = document.getElementById('clusterModeWrap');
      if (clusterModeWrap) clusterModeWrap.style.display = 'none';
      if (bookmapWrap) bookmapWrap.style.display = 'none';
      if (whaleWrap) whaleWrap.style.display = 'none';
      if (csTechBar) csTechBar.style.display = 'none';
    } else if (view === 'split') {
      if (fpTools) fpTools.style.display = 'inline-flex';
      if (clusterWrap) clusterWrap.style.display = 'none';
      const clusterModeWrap = document.getElementById('clusterModeWrap');
      if (clusterModeWrap) clusterModeWrap.style.display = 'none';
      if (bookmapWrap) bookmapWrap.style.display = 'inline-flex';
      if (whaleWrap) whaleWrap.style.display = 'inline-flex';
      if (csTechBar) csTechBar.style.display = 'none';
    }
  }

  setView(view) {
    this.currentView = view;
    this.needsRedraw = true;
    this._updateContextToolbar(view);

    // Synchronize all view switcher buttons (Top header, Mobile Bottom Dock, Floating Island)
    document.querySelectorAll('.view-switchers .nav-btn, .mobile-module-dock .mob-module-tab, .mobile-quick-switcher .mqs-btn').forEach(b => {
      if (b.dataset.view) {
        b.classList.toggle('active', b.dataset.view === view);
      }
    });
    const tvContainer = document.getElementById('tvCandleChart');
    if (tvContainer && view !== 'candlestick') tvContainer.style.display = 'none';
    if (view === 'bookmap') {
      this.bookmapCanvas.style.display = 'block';
      this.bookmapCanvas.style.width = '100%';
      this.footprintCanvas.style.display = 'none';
    } else if (view === 'clusterdelta') {
      this.bookmapCanvas.style.display = 'none';
      this.footprintCanvas.style.display = 'block';
      this.footprintCanvas.style.left = '0';
      this.footprintCanvas.style.width = '100%';
      if (this.footprint) {
        this.footprint.setViewMode('clusterdelta');
        this.footprint.setClusterStep(0.50);
        document.querySelectorAll('.fp-mode-btn').forEach(b => {
          b.classList.toggle('active', b.dataset.mode === 'clusterdelta');
        });
        document.querySelectorAll('.step-btn').forEach(b => {
          b.classList.toggle('active', b.dataset.step === '0.50');
        });
      }
      // v139.1: If active TF was pre-fetched in lite OHLC mode, silently hydrate full clusters now!
      const cdTf = String(this.currentTimeframe || 'M1').toUpperCase();
      const cdCached = this._tfCandleCache && this._tfCandleCache[cdTf];
      if (!cdCached || !cdCached.hasClusters) {
        this.loadHistoricalCandles(cdTf);
      }

    } else if (view === 'footprint') {
      this.bookmapCanvas.style.display = 'none';
      this.footprintCanvas.style.display = 'block';
      this.footprintCanvas.style.left = '0';
      this.footprintCanvas.style.width = '100%';
      // Mobile Optimization: Auto-collapse DOM on narrow screens (< 768px) so Footprint gets full 100% width
      if (window.innerWidth < 768) {
        const domSidebar = document.getElementById('domSidebar');
        if (domSidebar && domSidebar.style.display !== 'none') {
          domSidebar.style.display = 'none';
          document.querySelectorAll('.btn-toggle-dom').forEach(b => b.classList.remove('active'));
        }
      }
      if (this.footprint) {
        this.footprint.setViewMode('bid_ask_profile');
        this.footprint.centerVertical();
        this.footprint.setClusterStep(0.25, false);
        document.querySelectorAll('.fp-mode-btn').forEach(b => {
          b.classList.toggle('active', b.dataset.mode === 'bid_ask_profile');
        });
        document.querySelectorAll('.step-btn').forEach(b => {
          b.classList.toggle('active', b.dataset.step === 'auto');
        });
        if (this.latestSnapshot) {
          this.footprint.render(this.latestSnapshot);
        }
      }
      // v139.1: If active TF was pre-fetched in lite OHLC mode, silently hydrate full clusters now!
      const fpTf = String(this.currentTimeframe || 'M1').toUpperCase();
      const fpCached = this._tfCandleCache && this._tfCandleCache[fpTf];
      if (!fpCached || !fpCached.hasClusters) {
        this.loadHistoricalCandles(fpTf);
      }
    } else if (view === 'candlestick') {
      const viewport = document.getElementById('chartViewport');
      if (viewport) viewport.classList.remove('split-mode-vertical');
      this.bookmapCanvas.style.display = 'none';
      this.footprintCanvas.style.display = 'block';
      this.footprintCanvas.style.left = '0';
      this.footprintCanvas.style.top = '0';
      this.footprintCanvas.style.width = '100%';
      this.footprintCanvas.style.height = '100%';
      if (this.footprint) {
        this.footprint.setViewMode('candlestick');
        this.footprint.centerVertical();
        if (this.latestSnapshot) {
          this.footprint.render(this.latestSnapshot);
        }
      }
    } else if (view === 'split') {
      this.bookmapCanvas.style.display = 'block';
      this.footprintCanvas.style.display = 'block';
      const isMobilePortrait = window.innerWidth <= 900 || window.innerHeight > window.innerWidth;
      const viewport = document.getElementById('chartViewport');
      if (isMobilePortrait) {
        if (viewport) viewport.classList.add('split-mode-vertical');
        this.bookmapCanvas.style.width = '100%';
        this.bookmapCanvas.style.height = '50%';
        this.bookmapCanvas.style.top = '0';
        this.bookmapCanvas.style.left = '0';
        this.footprintCanvas.style.width = '100%';
        this.footprintCanvas.style.height = '50%';
        this.footprintCanvas.style.top = '50%';
        this.footprintCanvas.style.left = '0';
      } else {
        if (viewport) viewport.classList.remove('split-mode-vertical');
        this.bookmapCanvas.style.width = '50%';
        this.bookmapCanvas.style.height = '100%';
        this.bookmapCanvas.style.top = '0';
        this.bookmapCanvas.style.left = '0';
        this.footprintCanvas.style.width = '50%';
        this.footprintCanvas.style.height = '100%';
        this.footprintCanvas.style.top = '0';
        this.footprintCanvas.style.left = '50%';
      }
    }
    setTimeout(() => {
      window.dispatchEvent(new Event('resize'));
    }, 20);
  }

  _playExecutionChime(isBuy = true) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(isBuy ? 587.33 : 440.0, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(isBuy ? 880.0 : 329.63, ctx.currentTime + 0.12);
      gain.gain.setValueAtTime(0.18, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.15);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.16);
    } catch (e) {}
  }

  async sendTrade(action, overrideLot) {
    const inputFastLot = document.getElementById('inputFastLot');
    let volume = 0.05;
    if (overrideLot !== undefined && overrideLot !== null && !isNaN(overrideLot) && overrideLot > 0) {
      volume = overrideLot;
    } else if (inputFastLot && parseFloat(inputFastLot.value) > 0) {
      volume = parseFloat(inputFastLot.value);
    } else if (this.inputLot && parseFloat(this.inputLot.value) > 0) {
      volume = parseFloat(this.inputLot.value);
    }

    const slPips = parseFloat(this.inputSL ? this.inputSL.value : 40) || 40;
    const tpPips = parseFloat(this.inputTP ? this.inputTP.value : 80) || 80;

    this._playExecutionChime(action.toUpperCase() === 'BUY');
    try {
      const t0 = performance.now();
      const res = await fetch('/api/trade', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: action.toUpperCase(),
          volume: volume,
          sl_pips: slPips,
          tp_pips: tpPips
        })
      });
      const data = await res.json();
      const lat = Math.round(performance.now() - t0);
      if (data.status === 'success') {
        this.showToast(`⚡ ${action.toUpperCase()} ${volume.toFixed(2)}L BERJAYA! [${lat}ms] ${data.message || ''}`);
      } else {
        this.showToast(`🚨 ${data.message || 'Ralat tempahan'}`);
      }
    } catch (err) {
      this.showToast('Order failed: ' + err.message);
    }
  }

  async closeSinglePosition(ticket) {
    try {
      const res = await fetch('/api/close', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket: parseInt(ticket) })
      });
      const data = await res.json();
      this.showToast(data.message);
    } catch (err) {
      this.showToast('Close failed: ' + err.message);
    }
  }

  _startHfHttpLiveStream() {
    if (this._hfStreamTimer) return;
    console.log('[HF Live Stream] Mengaktifkan suapan HTTP Masa Nyata (ZeroGPU Proxy Bypass)...');
    const banner = document.getElementById('reconnectBanner');
    if (banner) banner.style.display = 'none';
    let isFirst = true;
    const synthTrades = [];
    const synthHeatmap = [];

    const pollTick = async () => {
      if (this._isSessionKicked) return;
      const t0 = performance.now();
      try {
        // 1. Try direct /api/snapshot endpoint first (paint instant lightweight tick 0 in <0.4s, then load full history on tick 1)
        this._hfPollCount = (this._hfPollCount || 0) + 1;
        const wantInitial = (this._hfPollCount === 2);
        const snapRes = await fetch(`/api/snapshot?initial=${wantInitial ? 'true' : 'false'}`);
        if (snapRes.ok) {
          const snapshot = await snapRes.json();
          isFirst = false;
          const rtt = Math.round(performance.now() - t0);
          snapshot.last_tick_age_ms = rtt;
          this._ingestSnapshotPayload(snapshot);
          return;
        }
      } catch (e) {}

      // 2. Fallback: Compose full live snapshot from /api/status + /api/history + /api/signals (works immediately via Hot-Reload!)
      try {
        const [stRes, histRes, sigRes] = await Promise.all([
          fetch('/api/status'),
          fetch('/api/history?limit=80'),
          fetch('/api/signals')
        ]);
        if (!stRes.ok) return;
        const st = await stRes.json();
        const hist = histRes.ok ? await histRes.json() : { candles: [] };
        const sigData = sigRes.ok ? await sigRes.json() : { signals: [] };
        const rtt = Math.round(performance.now() - t0);
        const nowMs = Date.now();
        const p = st.last_price || st.bid || 3520.0;
        const bid = st.bid || (p - 0.30);
        const ask = st.ask || (p + 0.35);
        const candles = hist.candles || [];
        const curCandle = candles.length > 0 ? candles[candles.length - 1] : null;

        // v140.1: ZERO synthetic Math.sin L2 book or fake trade bubbles in HF fallback!
        const bids = {};
        const asks = {};
        this._lastHfPrice = p;

        let totalCvd = 0;
        let hi = p + 5, lo = p - 5;
        if (candles.length > 0) {
          hi = Math.max(...candles.map(c => c.high || p));
          lo = Math.min(...candles.map(c => c.low || p));
          totalCvd = candles.reduce((acc, c) => acc + (c.delta || 0), 0);
        }

        const composedSnapshot = {
          symbol: st.symbol || 'XAUUSD.m',
          timeframe: hist.timeframe || this.currentTimeframe || 'M1',
          connected: true,
          simulation: false,
          feed_source: st.feed_source || 'swissquote',
          feed_label: st.feed_label || 'SWISSQUOTE BANK LIVE (Cloud)',
          server_time_ms: nowMs,
          last_tick_age_ms: rtt,
          bid: bid,
          ask: ask,
          spread: st.spread || +(ask - bid).toFixed(2),
          last_price: p,
          cvd: +totalCvd.toFixed(1),
          vwap: { value: +((hi + lo) / 2).toFixed(2) },
          sessions: {
            active_session: 'LONDON / NY',
            daily_open: candles[0] ? candles[0].open : p,
            pdh: +(hi + 1.5).toFixed(2),
            pdl: +(lo - 1.5).toFixed(2),
            asian_high: +hi.toFixed(2),
            asian_low: +lo.toFixed(2),
            m15_res: +hi.toFixed(2),
            m15_sup: +lo.toFixed(2),
            h1_res: +(hi + 1.0).toFixed(2),
            h1_sup: +(lo - 1.0).toFixed(2)
          },
          session_vp: {
            dpoc: curCandle ? (curCandle.poc || p) : p,
            vah: +(hi - 0.5).toFixed(2),
            val: +(lo + 0.5).toFixed(2),
            max_bucket_vol: 100,
            buckets: []
          },
          candles: candles,
          current_candle: curCandle,
          trades: synthTrades,
          heatmap: synthHeatmap,
          order_book: { bids, asks },
          bookmap_signals: sigData.signals || []
        };
        this._ingestSnapshotPayload(composedSnapshot);
      } catch (err) {
        console.warn('[HF Stream Poll]', err);
      }
    };

    let isPolling = false;
    const fastPoll = async () => {
      if (isPolling) return;
      isPolling = true;
      try { await pollTick(); } finally { isPolling = false; }
    };
    fastPoll();
    this._hfStreamTimer = setInterval(fastPoll, 320);
  }

  _ingestSnapshotPayload(snapshot) {
    if (!snapshot) return;
    if (snapshot.type === 'session_kicked') {
      this._isSessionKicked = true;
      try { localStorage.removeItem('session_id'); } catch (e) {}
      try { if (this.ws) this.ws.close(); } catch (e) {}
      window.location.href = '/login?msg=kicked_other_device';
      return;
    }
    this.latestSnapshot = snapshot;
    if (typeof snapshot.user_allow_signals === 'boolean') {
      this._applyUserSignalPermission(snapshot.user_allow_signals);
    }
    if (this.bookmap && typeof this.bookmap.ingestSnapshot === 'function') {
      try { this.bookmap.ingestSnapshot(snapshot); } catch (e) {}
    }
    if (this.footprint && snapshot.candles && typeof this.footprint.mergeLiveCandles === 'function') {
      try { this.footprint.mergeLiveCandles(snapshot.candles); } catch (e) {}
    }
    if (this.isPageHidden) {
      const now = Date.now();
      if (now - this._lastBgRenderTime < 2500) return;
      this._lastBgRenderTime = now;
    }
    this.needsRedraw = true;
    this._updateUI(snapshot);
  }

  _connectWebSocket() {
    if (window.location.hostname.endsWith('.hf.space')) {
      this._startHfHttpLiveStream();
      return;
    }
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const token = localStorage.getItem('session_id') || '';
    const tokenQuery = token ? `?token=${encodeURIComponent(token)}` : '';
    const wsPath = window.location.hostname.endsWith('.hf.space') ? '/gradio_api/gof/ws' : '/ws';
    const wsUrl = `${protocol}//${window.location.host}${wsPath}${tokenQuery}`;
    this.ws = new WebSocket(wsUrl);

    this.ws.onopen = () => {
      console.log('[WS] Connected to XAUUSD Order Flow Engine');
      const banner = document.getElementById('reconnectBanner');
      if (banner) banner.style.display = 'none';
    };

    this.ws.onmessage = (event) => {
      try {
        const snapshot = JSON.parse(event.data);
        if (snapshot && snapshot.type === 'session_kicked') {
          this._isSessionKicked = true;
          try { localStorage.removeItem('session_id'); } catch (e) {}
          try { if (this.ws) this.ws.close(); } catch (e) {}
          window.location.href = '/login?msg=kicked_other_device';
          return;
        }
        if (snapshot && snapshot.type === 'pong' && snapshot.ts) {
          const rtt = Math.max(1, Date.now() - snapshot.ts);
          if (this.elTickLatency) {
            this.elTickLatency.textContent = `${rtt}ms RTT`;
            this.elTickLatency.style.color = rtt <= 120 ? '#22c55e' : (rtt <= 300 ? '#f59e0b' : '#ef4444');
          }
          return;
        }
        this.latestSnapshot = snapshot;
        if (typeof snapshot.user_allow_signals === 'boolean') {
          this._applyUserSignalPermission(snapshot.user_allow_signals);
        }
        // 24/7 Simultaneous Module Data Ingestion: ALL modules (Bookmap, Cluster, Footprint) ingest every tick in background!
        if (this.bookmap && typeof this.bookmap.ingestSnapshot === 'function') {
          try { this.bookmap.ingestSnapshot(snapshot); } catch (e) {}
        }
        if (this.footprint && snapshot.candles && typeof this.footprint.mergeLiveCandles === 'function') {
          try { this.footprint.mergeLiveCandles(snapshot.candles); } catch (e) {}
        }

        // Battery Saver: throttle DOM/Canvas painting when tab is hidden, while data buffers continue 100% non-stop above!
        if (this.isPageHidden) {
          const now = Date.now();
          if (now - this._lastBgRenderTime < 2500) {
            return;
          }
          this._lastBgRenderTime = now;
        }
        this.needsRedraw = true;
        this._updateUI(snapshot);
      } catch (err) {
        console.error('[WS] Parse error:', err);
      }
    };

    this.ws.onclose = () => {
      if (this._pingInterval) clearInterval(this._pingInterval);
      if (this._isSessionKicked) return;
      console.log('[WS] Disconnected, retrying in 2s...');
      const banner = document.getElementById('reconnectBanner');
      if (banner) banner.style.display = 'flex';
      setTimeout(() => this._connectWebSocket(), 2000);
    };

    this.ws.onerror = (err) => {
      console.error('[WS] Error:', err);
      const banner = document.getElementById('reconnectBanner');
      if (banner) banner.style.display = 'flex';
    };
  }

  _updateUI(s) {
    // Header Ticker
    this.elSymbol.textContent = s.symbol || 'XAUUSD';
    this.elPrice.textContent = (s.last_price || s.ask || 0).toFixed(2);
    this.elSpread.textContent = `Spread: ${(s.spread || 0).toFixed(2)}`;

    // 1s Real-Time Precision Badge
    if (this.elTickClock) {
      if (s.server_time_ms) {
        this.elTickClock.textContent = this.formatTime12h(s.server_time_ms);
      } else if (s.server_time_iso) {
        this.elTickClock.textContent = s.server_time_iso;
      }
    }
    if (this.elTickLatency) {
      const age = s.last_tick_age_ms !== undefined ? s.last_tick_age_ms : 0;
      this.elTickLatency.textContent = `${age}ms`;
      this.elTickLatency.style.color = age <= 1200 ? '#22c55e' : (age <= 2500 ? '#f59e0b' : '#ef4444');
    }
    if (this.elTickCadence) {
      this.elTickCadence.textContent = s.feed_source === 'swissquote' ? '1s SWISSQUOTE' : '1s MT5 BROKER';
    }
    // v136.2 Update High-Impact News Dock Badge, Live Dock Tab Cards & 5-Minute Pre-News Auto Popup
    if (s.macro_news) {
      this._latestMacroNews = s.macro_news;
      this._latestNewsShield = s.news_shield || null;
      this._updateNewsDockBadge(s.macro_news, s.news_shield || null);
      this._checkPreNewsAutoPopup(s.macro_news);
      const newsPane = document.getElementById('tabPaneNews');
      if (newsPane && newsPane.style.display === 'block' && !this.isDockCollapsed) {
        // Live-update telemetry cards without disturbing Calculator input
        this.renderMacroNewsModal(s.macro_news, false);
      }
    }

    if (this.elTickVelocity) {
      const tv = s.tick_velocity_1s || 1;
      const pv = s.price_velocity_1s !== undefined ? s.price_velocity_1s : 0.0;
      this.elTickVelocity.textContent = `${tv} t/s`;

      const gauge = document.getElementById('tapeSpeedGauge');
      const fill = document.getElementById('tapeSpeedFill');
      const tag = document.getElementById('tapeSpeedTag');

      if (gauge && fill && tag) {
        const pct = Math.min(100, Math.max(10, Math.round((tv / 20) * 100)));
        fill.style.width = pct + '%';
        gauge.classList.remove('speed-active', 'speed-surge', 'speed-burst');

        if (tv >= 15) {
          gauge.classList.add('speed-burst');
          tag.textContent = '⚡ HFT BURST';
          fill.style.background = '#ef4444';
          this.elTickVelocity.style.color = '#f87171';
        } else if (tv >= 9) {
          gauge.classList.add('speed-surge');
          tag.textContent = '🔥 SURGE';
          fill.style.background = '#f97316';
          this.elTickVelocity.style.color = '#fb923c';
        } else if (tv >= 4) {
          gauge.classList.add('speed-active');
          tag.textContent = 'AKTIF';
          fill.style.background = '#fbbf24';
          this.elTickVelocity.style.color = '#fbbf24';
        } else {
          tag.textContent = 'NORMAL';
          fill.style.background = '#38bdf8';
          this.elTickVelocity.style.color = '#38bdf8';
        }
      }
    }
    if (this.elActiveSession && s.sessions && s.sessions.active_session) {
      const sw = s.sessions.sweep_alert;
      const hasFreshSweep = sw && (Date.now() - sw.timestamp < 45000);
      this.elActiveSession.textContent = hasFreshSweep ? `${sw.badge}` : `SESI: ${s.sessions.active_session}`;
      if (hasFreshSweep && this.audioEnabled && (Date.now() - this._lastSweepChimeTime > 20000)) {
        this._lastSweepChimeTime = Date.now();
        this.playInstitutionalChime('SWEEP');
      }
    }
    // v118.0: Live High-Impact USD News Freeze (-5m before -> +10m after) Header Badge
    const newsHdrBadge = document.getElementById('newsFreezeHeaderBadge');
    const newsHdrTxt = document.getElementById('txtNewsFreezeHeader');
    if (newsHdrBadge && newsHdrTxt && s.news_shield) {
      const ns = s.news_shield;
      if (ns.is_blocked) {
        const rem = Number(ns.freeze_remaining_sec || 0);
        const rm = Math.floor(rem / 60);
        const rs = String(rem % 60).padStart(2, '0');
        newsHdrBadge.style.display = 'inline-flex';
        newsHdrBadge.style.background = 'rgba(239, 68, 68, 0.24)';
        newsHdrBadge.style.borderColor = '#ef4444';
        newsHdrBadge.style.color = '#fecaca';
        newsHdrTxt.textContent = ns.is_news_freeze
          ? `❄️ BEKU NEWS: ${ns.event_name || 'USD'} (${rm}m ${rs}s)`
          : `🚨 BEKU VOLATILITI (Δ$${Number(ns.price_jump_10s || 0).toFixed(2)})`;
        newsHdrBadge.title = ns.headline || 'Signal dibekukan (-5m sebelum / +10m selepas berita merah USD)';
      } else if (ns.next_event_in_sec > 0 && ns.next_event_in_sec <= 3600) {
        const um = Math.max(1, Math.floor(ns.next_event_in_sec / 60));
        newsHdrBadge.style.display = 'inline-flex';
        newsHdrBadge.style.background = 'rgba(245, 158, 11, 0.14)';
        newsHdrBadge.style.borderColor = '#f59e0b';
        newsHdrBadge.style.color = '#fde047';
        newsHdrTxt.textContent = `📅 NEWS: ${ns.next_event_name || 'USD'} (${um}m lagi)`;
        newsHdrBadge.title = ns.headline || 'Signal akan dibekukan automatik 5 minit sebelum berita merah USD';
      } else {
        newsHdrBadge.style.display = 'none';
      }
    }
    // v131.0 Fasa 3: Live Daily Choppy-Market Shield (3-SL Auto A+ Guard) Header Pill
    const choppyBadge = document.getElementById('choppyShieldHeaderBadge');
    const choppyTxt = document.getElementById('txtChoppyShieldHeader');
    if (choppyBadge && choppyTxt) {
      const cs = s.choppy_shield;
      if (cs && cs.active) {
        choppyBadge.style.display = 'inline-flex';
        choppyTxt.textContent = cs.badge || `🛡️ CHOPPY (${cs.streak || 3} SL • A+ ONLY)`;
      } else {
        choppyBadge.style.display = 'none';
      }
    }
    // v133.1 + v218.1: Live Proactive Sideways & Market-Closed Header Pill
    const swBadge = document.getElementById('sidewaysShieldHeaderBadge');
    const swTxt = document.getElementById('txtSidewaysShieldHeader');
    if (swBadge && swTxt) {
      const mc = s.market_closed_state;
      const sw = s.sideways_shield;
      if (mc && mc.closed) {
        swBadge.style.display = 'inline-flex';
        swBadge.style.borderColor = '#ef4444';
        swBadge.style.color = '#fca5a5';
        swTxt.textContent = `⏸️ MARKET CLOSED (${mc.reason || 'PASARAN TUTUP'})`;
        swBadge.title = `Pasaran spot XAUUSD sedang ditutup/beku (${mc.reason || 'MARKET CLOSED'}). Penjanaan signal baharu dihentikan sementara sehingga pasaran dibuka semula.`;
      } else if (sw && sw.active) {
        swBadge.style.display = 'inline-flex';
        swBadge.style.borderColor = '';
        swBadge.style.color = '';
        swTxt.textContent = sw.badge || `⏸️ SIDEWAY ($${Number(sw.range || 0).toFixed(1)} • A+ ZON SAHAJA)`;
        swBadge.title = `Pasaran Sideway (${sw.reason || 'JULAT SEMPIT'}) — Julat 1J: $${Number(sw.range || 0).toFixed(2)} | Kecekapan: ${Math.round(Number(sw.eff || 0) * 100)}% | Silangan Tengah: ${sw.crosses || 0}x. Signal Tier 4 tengah julat disekat; hanya A+/S+ di bucu SNR & Bank Wall dibenarkan.`;
      } else {
        swBadge.style.display = 'none';
      }
    }

    // v132.0: Live Nearest Valid SNR / SBR / RBS Distance Strip at Top of DOM Sidebar
    const elNearRes = document.getElementById('domNearRes');
    const elNearSup = document.getElementById('domNearSup');
    if (elNearRes && elNearSup && typeof window.getMasterBookmapSnrLevels === 'function') {
      const lpDom = Number(s.last_price || s.bid || 0);
      if (lpDom > 100) {
        const snrLvls = window.getMasterBookmapSnrLevels(s.sessions || {}, lpDom).filter(lv => lv && lv.valid && !lv.isGreyInvalid);
        const above = snrLvls.filter(lv => lv.price >= lpDom + 0.10).sort((a, b) => a.price - b.price)[0];
        const below = snrLvls.filter(lv => lv.price <= lpDom - 0.10).sort((a, b) => b.price - a.price)[0];
        elNearRes.textContent = above ? `RES +$${(above.price - lpDom).toFixed(2)} (${above.tf})` : 'RES: --';
        elNearSup.textContent = below ? `SUP -$${(lpDom - below.price).toFixed(2)} (${below.tf})` : 'SUP: --';
      }
    }

    if (this.btnToggleNewsShield && s.news_shield) {
      const ns = s.news_shield;
      if (!ns.enabled) {
        this.btnToggleNewsShield.textContent = '🛡️ Berita: OFF';
        this.btnToggleNewsShield.style.borderColor = '#64748b';
        this.btnToggleNewsShield.style.color = '#94a3b8';
      } else if (ns.is_danger) {
        this.btnToggleNewsShield.textContent = '🚨 AWAS BERITA / VOLATILITI';
        this.btnToggleNewsShield.style.borderColor = '#ef4444';
        this.btnToggleNewsShield.style.color = '#f87171';
      } else {
        this.btnToggleNewsShield.textContent = '🛡️ Berita: AMAN';
        this.btnToggleNewsShield.style.borderColor = '#10b981';
        this.btnToggleNewsShield.style.color = '#34d399';
      }
      this.btnToggleNewsShield.title = ns.headline || 'Pelindung Berita USD';
    }

    // v128.0: Strictly Device-Locked Timeframe (ZERO server tug-of-war & NEVER overwrite active mobile dropdown!)
    const lockedTf = this.currentTimeframe || localStorage.getItem('gringgo_preferred_tf') || 'M1';
    document.querySelectorAll('.tf-btn').forEach(b => {
      if (b.dataset.tf === lockedTf) b.classList.add('active');
      else b.classList.remove('active');
    });
    const selMobSnap = document.getElementById('selTfMobile');
    if (selMobSnap && document.activeElement !== selMobSnap && selMobSnap.value !== lockedTf) {
      selMobSnap.value = lockedTf;
    }

    // Unified Live Feed Status Badge & Source Switcher
    if (this.elModeText) {
      if (s.feed_source === 'swissquote') {
        this.elModeText.textContent = 'SWISSQUOTE CLOUD';
        this.elModeText.style.color = '#00f0ff';
        if (this.btnToggleFeedSource) {
          this.btnToggleFeedSource.className = 'mode-badge live';
          this.btnToggleFeedSource.style.borderColor = '#00f0ff';
        }
      } else if (s.connected && !s.simulation) {
        this.elModeText.textContent = 'JUSTMARKETS MT5';
        this.elModeText.style.color = '#4ade80';
        if (this.btnToggleFeedSource) {
          this.btnToggleFeedSource.className = 'mode-badge live';
          this.btnToggleFeedSource.style.borderColor = '#22c55e';
        }
      } else {
        this.elModeText.textContent = 'DEMO SIMULATOR';
        this.elModeText.style.color = '#fbbf24';
        if (this.btnToggleFeedSource) {
          this.btnToggleFeedSource.className = 'mode-badge sim';
          this.btnToggleFeedSource.style.borderColor = '#f59e0b';
        }
      }
    }

    // Institutional Order Flow Telemetry in Header
    if (this.elHdrCvd) {
      const cvd = s.cvd || 0;
      this.elHdrCvd.textContent = `${cvd >= 0 ? '+' : ''}${cvd.toFixed(1)} L`;
      this.elHdrCvd.className = `acc-val ${cvd >= 0 ? 'profit-pos' : 'profit-neg'}`;
    }
    if (this.elHdrVwap) {
      const vwap = (s.vwap && (s.vwap.value || s.vwap.vwap)) ? (s.vwap.value || s.vwap.vwap) : (s.last_price || 0);
      this.elHdrVwap.textContent = `$${vwap.toFixed(2)}`;
    }
    if (this.elHdrDpoc) {
      const dpoc = (s.session_vp && s.session_vp.dpoc) ? s.session_vp.dpoc : (s.last_price || 0);
      this.elHdrDpoc.textContent = `$${dpoc.toFixed(2)}`;
    }

    // Account (if elements exist)
    if (s.account && this.elAccEquity) {
      this.elAccEquity.textContent = `$${(s.account.equity || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      if (this.elAccBalance) {
        this.elAccBalance.textContent = `$${(s.account.balance || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      }
      const profit = s.account.profit || 0;
      if (this.elAccProfit) {
        this.elAccProfit.textContent = `${profit >= 0 ? '+' : ''}$${profit.toFixed(2)}`;
        this.elAccProfit.className = `acc-val ${profit >= 0 ? 'profit-pos' : 'profit-neg'}`;
      }
    }

    // Big Buttons Price Preview
    const buySub = document.getElementById('buySubprice');
    const sellSub = document.getElementById('sellSubprice');
    if (buySub && s.ask) buySub.textContent = `@ ${s.ask.toFixed(2)}`;
    if (sellSub && s.bid) sellSub.textContent = `@ ${s.bid.toFixed(2)}`;

    // Update Executive Smart Market Radar
    if (s.market_radar) {
      const radar = s.market_radar;
      const pill = document.getElementById('radarStatusPill');
      const headline = document.getElementById('radarHeadline');
      const advice = document.getElementById('radarAdviceText');
      const meter = document.getElementById('radarMeterFill');
      const pct = document.getElementById('radarStrengthPct');

      if (pill) {
        pill.className = `radar-status-pill ${radar.bias === 'BUY' ? 'bullish' : (radar.bias === 'SELL' ? 'bearish' : 'neutral')}`;
      }
      if (headline) {
        const shortBias = radar.bias === 'BUY' ? '🟢 BULLS' : (radar.bias === 'SELL' ? '🔴 BEARS' : '⚪ NEUTRAL');
        headline.textContent = `${shortBias} (${radar.strength || 50}%)`;
        headline.title = radar.headline || '';
      }
      if (advice) advice.textContent = radar.action_hint || radar.summary;
      if (meter) {
        meter.style.width = `${radar.strength}%`;
        meter.style.backgroundColor = radar.bias === 'BUY' ? '#00e676' : (radar.bias === 'SELL' ? '#ff3366' : '#ffb703');
      }
      if (pct) pct.textContent = `${radar.strength}%`;
    }

    // Update Multi-Timeframe Confluence Matrix Strip (M1, M5, M15, H1)
    if (s.mtf_confluence) {
      const mtf = s.mtf_confluence;
      const updatePill = (id, info) => {
        const el = document.getElementById(id);
        if (!el || !info) return;
        const isBuy = info.bias === 'BUY';
        const isSell = info.bias === 'SELL';
        el.textContent = `${info.label}: ${isBuy ? '🟢 BUY' : (isSell ? '🔴 SELL' : '⚪ NEUT')}`;
        el.style.backgroundColor = isBuy ? 'rgba(0, 230, 118, 0.16)' : (isSell ? 'rgba(255, 51, 102, 0.16)' : '#111b2b');
        el.style.borderColor = isBuy ? '#00e676' : (isSell ? '#ff3366' : '#273b54');
        el.style.color = isBuy ? '#4ade80' : (isSell ? '#fb7185' : '#94a3b8');
      };
      updatePill('mtfPillM1', mtf.m1);
      updatePill('mtfPillM5', mtf.m5);
      updatePill('mtfPillM15', mtf.m15);
      updatePill('mtfPillH1', mtf.h1);

      const mtfHdr = document.getElementById('mtfHeadline');
      if (mtfHdr && mtf.headline) {
        mtfHdr.textContent = `${mtf.headline} (${mtf.score_pct}%)`;
        mtfHdr.style.color = mtf.overall === 'STRONG_BUY' ? '#4ade80' : (mtf.overall === 'STRONG_SELL' ? '#fb7185' : '#00f0ff');
      }

      // Feature 7: Voice AI Automated Callout for 100% Confluence + Shark Setup
      if (mtf.score_pct === 100 && (mtf.overall === 'STRONG_BUY' || mtf.overall === 'STRONG_SELL')) {
        const now = Date.now();
        if (!this._lastConfluenceVoiceTime || now - this._lastConfluenceVoiceTime > 60000) {
          this._lastConfluenceVoiceTime = now;
          const dir = mtf.overall === 'STRONG_BUY' ? 'belian' : 'jualan';
          if (this.bookmap && this.bookmap.speakAlert) {
            this.bookmap.speakAlert(`Konfluensi ${dir} sempurna empat jangka masa dikesan. Peluang dagangan institusi berkualiti tinggi.`);
          }
        }
      }
    }

    // Update Prop-Firm Smart Drawdown Shield Badge
    if (s.prop_firm_shield) {
      const pf = s.prop_firm_shield;
      const badge = document.getElementById('propFirmBadge');
      const txt = document.getElementById('propFirmStatusText');
      if (badge && txt) {
        if (pf.is_locked) {
          badge.style.backgroundColor = 'rgba(239, 68, 68, 0.28)';
          badge.style.borderColor = '#ef4444';
          badge.style.color = '#fca5a5';
          txt.textContent = `🚨 DIKUNCI (DD: ${pf.current_drawdown_pct}%)`;
        } else if (pf.current_drawdown_pct >= 2.5) {
          badge.style.backgroundColor = 'rgba(245, 158, 11, 0.22)';
          badge.style.borderColor = '#f59e0b';
          badge.style.color = '#fde047';
          txt.textContent = `⚠️ AWAS (DD: ${pf.current_drawdown_pct}% / ${pf.max_daily_loss_pct}%)`;
        } else {
          badge.style.backgroundColor = 'rgba(16, 185, 129, 0.14)';
          badge.style.borderColor = '#10b981';
          badge.style.color = '#34d399';
          txt.textContent = `AMAN (DD: ${pf.current_drawdown_pct}% / ${pf.max_daily_loss_pct}%)`;
        }
      }
    }

    // Update Spoofing Pulling/Stacking Active Alert Pill
    const spoofPill = document.getElementById('spoofAlertPill');
    const spoofTxt = document.getElementById('spoofAlertText');
    if (spoofPill && spoofTxt) {
      if (s.spoof_events && s.spoof_events.length > 0) {
        const lastSp = s.spoof_events[s.spoof_events.length - 1];
        if (Date.now() - lastSp.timestamp < 12000) {
          spoofPill.style.display = 'none';
          spoofTxt.textContent = lastSp.badge;
          const isPull = lastSp.type === 'PULLING';
          spoofPill.style.backgroundColor = isPull ? 'rgba(239, 68, 68, 0.26)' : 'rgba(0, 240, 255, 0.20)';
          spoofPill.style.borderColor = isPull ? '#ef4444' : '#00f0ff';
          spoofPill.style.color = isPull ? '#fca5a5' : '#7dd3fc';
        } else {
          spoofPill.style.display = 'none';
        }
      } else {
        spoofPill.style.display = 'none';
      }
    }

    // Update Tables
    this._renderPositions(s.positions || []);
    this._renderTape(s.trades || []);
    this._detectInsights(s);

    // Evaluate Live Signals Win/Loss Status against Real-Time Price
    this._evaluateSignals(s);

    // Update Quad-Confluence Signal Dashboard
    this._updateConfluenceDashboard(s);
    this._updatePrecisionDashboard(s);
  }

  _updatePrecisionDashboard(s) {
    if (!s || !s.precision_panel) return;
    const pp = s.precision_panel;
    const ft = s.forward_test_summary || {};
    const sig = String(pp.signal || 'WAIT').toUpperCase();
    const grade = String(pp.grade || 'NO TRADE').toUpperCase();
    const conf = Number(pp.confidence || 0);

    const toneColor = (val) => {
      const u = String(val || '').toUpperCase();
      if (u.includes('BULL') || u.includes('BUY') || u.includes('POSITIVE') || u.includes('RISING') || u.includes('BID') || u === 'SELL-SIDE') return '#34d399';
      if (u.includes('BEAR') || u.includes('SELL') || u.includes('NEGATIVE') || u.includes('FALLING') || u.includes('ASK') || u === 'BUY-SIDE') return '#f87171';
      return '#cbd5e1';
    };

    const dockBadge = document.getElementById('badgePrecisionDock');
    if (dockBadge) {
      dockBadge.textContent = `${conf}/100 ${sig === 'WAIT' ? grade : sig + ' ' + grade}`;
      if (sig === 'BUY') {
        dockBadge.style.color = '#34d399';
        dockBadge.style.borderColor = '#34d399';
        dockBadge.style.background = 'rgba(16,185,129,0.2)';
      } else if (sig === 'SELL') {
        dockBadge.style.color = '#f87171';
        dockBadge.style.borderColor = '#f87171';
        dockBadge.style.background = 'rgba(244,63,94,0.2)';
      } else {
        dockBadge.style.color = '#e2e8f0';
        dockBadge.style.borderColor = 'rgba(148,163,184,0.5)';
        dockBadge.style.background = 'rgba(148,163,184,0.18)';
      }
    }

    // v141.0: Always update Top Header ENGINE 1 Market Regime Pill (even when Precision tab is collapsed!)
    const mr = s.market_regime || pp.market_regime;
    if (mr && mr.regime) {
      const topPill = document.getElementById('topRegimePill');
      const topTxt = document.getElementById('txtTopRegime');
      const rm = mr.metrics || {};
      const col = mr.color || '#94a3b8';
      if (topTxt) {
        const adxVal = Number(rm.adx_h1 || 0);
        const adxTag = adxVal > 0 ? ` • ADX ${rm.adx_h1}` : '';
        // v177.0 Reconcile ADX < 20 pill: show WEAK BEAR / WEAK BULL (consistent with SIDEWAY pill, zero contradiction!)
        let regLbl = String(mr.regime || '');
        if (adxVal > 0 && adxVal < 20 && regLbl.includes('TRENDING')) {
          regLbl = regLbl.includes('BEAR') ? 'WEAK BEAR / SIDEWAY' : 'WEAK BULL / SIDEWAY';
        }
        topTxt.textContent = `${regLbl}${adxTag}`;
      }
      if (topPill) {
        topPill.style.color = col;
        topPill.style.borderColor = col;
        topPill.style.background = `${col}22`;
        topPill.title = `ENGINE 1: ${mr.regime}\n${mr.reason || ''}\nAktif: ${(mr.allowed_strategies || []).join(', ')}`;
      }
    }

    // v154.0: Always update Compact Lilin [4] AI Precision HUD Bar when visible (even when bottom Precision tab is closed!)
    this._renderCandleAiHud(s, pp);

    // Only update heavy inner DOM nodes when Precision tab is visible
    const pane = document.getElementById('tabPanePrecision');
    if (!pane || pane.style.display === 'none') return;

    const setEl = (id, txt, col) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.textContent = txt;
      if (col) el.style.color = col;
    };

    const sigCol = sig === 'BUY' ? '#00e676' : (sig === 'SELL' ? '#ff5252' : '#94a3b8');
    setEl('precSignalText', sig, sigCol);
    setEl('precConfidenceText', `${conf}/100`, conf >= 90 ? '#00e676' : (conf >= 80 ? '#38bdf8' : (conf >= 70 ? '#fbbf24' : '#94a3b8')));

    const gradeEl = document.getElementById('precGradeBadge');
    if (gradeEl) {
      gradeEl.textContent = grade;
      if (grade === 'A+') {
        gradeEl.style.background = 'rgba(0,230,118,0.22)';
        gradeEl.style.color = '#00e676';
      } else if (grade === 'A') {
        gradeEl.style.background = 'rgba(56,189,248,0.22)';
        gradeEl.style.color = '#38bdf8';
      } else if (grade === 'WATCHLIST') {
        gradeEl.style.background = 'rgba(251,191,36,0.2)';
        gradeEl.style.color = '#fbbf24';
      } else {
        gradeEl.style.background = 'rgba(148,163,184,0.18)';
        gradeEl.style.color = '#94a3b8';
      }
    }

    const fmtP = (v) => (Number(v) > 100 ? `$${Number(v).toFixed(2)}` : '--');
    const hasActiveTrade = (sig === 'BUY' || sig === 'SELL');
    if (hasActiveTrade) {
      setEl('precEntryVal', fmtP(pp.entry));
      setEl('precSlVal', `${fmtP(pp.stop_loss)} (${Number(pp.sl_pips || 0).toFixed(0)}p)`);
      setEl('precTp1Val', fmtP(pp.tp1));
      setEl('precTp2Val', fmtP(pp.tp2));
      setEl('precTp3Val', fmtP(pp.tp3));
      setEl('precRrVal', pp.risk_reward || '1:2.0');
    } else {
      setEl('precEntryVal', '--');
      setEl('precSlVal', '--');
      setEl('precTp1Val', '--');
      setEl('precTp2Val', '--');
      setEl('precTp3Val', '--');
      setEl('precRrVal', '--');
    }

    setEl('precH1Bias', pp.h1_bias || 'NEUTRAL', toneColor(pp.h1_bias));
    setEl('precM15Liq', pp.m15_liquidity || 'NONE', toneColor(pp.m15_liquidity));
    setEl('precM5Struct', pp.m5_structure || 'NONE', toneColor(pp.m5_structure));
    setEl('precBookmap', pp.bookmap || 'NONE', toneColor(pp.bookmap));
    setEl('precFootprint', pp.footprint || 'NEUTRAL DELTA', toneColor(pp.footprint));
    setEl('precCvd', pp.cvd || 'FLAT', toneColor(pp.cvd));
    setEl('precDom', pp.dom || 'BALANCED', toneColor(pp.dom));

    const ftBadge = document.getElementById('precForwardTestBadge');
    if (ftBadge) {
      ftBadge.textContent = `Forward-Test: ${ft.closed_trades || 0}/${ft.target_trades || 100} closed | WR ${ft.empirical_win_rate_pct || 0}% | PF ${ft.profit_factor || 0} | ${Number(ft.net_pips || 0) >= 0 ? '+' : ''}${ft.net_pips || 0}p`;
    }
    const feedBadge = document.getElementById('precDataFeedBadge');
    if (feedBadge && s.bookmap_intel) {
      const bm = s.bookmap_intel;
      const l2Age = Number(bm.l2_age_s != null ? bm.l2_age_s : 999);
      const trCnt = Number(bm.real_trades_5m_count || 0);
      const isFresh = (l2Age <= 15 && trCnt > 0);
      feedBadge.textContent = `L2 ${l2Age < 900 ? l2Age.toFixed(1) + 's' : 'WAIT'} · TAPE ${trCnt}t (5m)`;
      feedBadge.style.color = isFresh ? '#10b981' : '#f59e0b';
      feedBadge.style.borderColor = 'transparent';
      feedBadge.style.background = 'transparent';
    }

    // v196.0: 3-Mode Strategy Selector + Institutional Confluence Pack Strip (IFVG · Breaker · Wyckoff · RSI Div)
    if (!this._precModeBound) {
      this._precModeBound = true;
      this._precUserMode = localStorage.getItem('gringgo_prec_mode_v196') || 'AUTO';
      document.querySelectorAll('.prec-mode-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          this._precUserMode = btn.getAttribute('data-mode') || 'AUTO';
          try { localStorage.setItem('gringgo_prec_mode_v196', this._precUserMode); } catch (_) {}
          this._applyPrecModeButtons();
        });
      });
      this._applyPrecModeButtons = () => {
        const curM = this._precUserMode || 'AUTO';
        document.querySelectorAll('.prec-mode-btn').forEach((b) => {
          const on = (b.getAttribute('data-mode') === curM);
          b.style.borderColor = on ? '#38bdf8' : '#334155';
          b.style.background = on ? 'rgba(56,189,248,0.18)' : '#0f172a';
          b.style.color = on ? '#38bdf8' : '#94a3b8';
        });
      };
      this._applyPrecModeButtons();
    }
    const ip = s.institutional_pack_state || null;
    if (this.footprint && s.ml_smc_knn_state) {
      this.footprint.mlSmcKnnState = s.ml_smc_knn_state;
    }
    if (this.footprint && s.harmonic_prz_state) {
      this.footprint.harmonicPrzState = s.harmonic_prz_state;
    }
    if (ip) {
      const uMode = this._precUserMode || 'AUTO';
      const modeMap = {
        TREND_FOLLOWING: 'MOD 1 TREND — RBR·DBD + BOS + FVG + VWAP + Order Flow',
        REVERSAL_HUNTER: 'MOD 2 REVERSAL — DBR·RBD + Liquidity Sweep + Wyckoff + IFVG/Breaker',
        INSTITUTIONAL_SCALPING: 'MOD 3 SCALP — Bookmap + Footprint + CVD + Imbalance (M5)',
      };
      const reasonEl = document.getElementById('precModeActiveReason');
      if (reasonEl) {
        if (uMode === 'AUTO') {
          reasonEl.textContent = `AUTO → ${ip.auto_mode_label || 'TREND'} (${ip.auto_mode_reason || '--'})`;
          reasonEl.style.color = '#38bdf8';
        } else {
          reasonEl.textContent = modeMap[uMode] || uMode;
          reasonEl.style.color = '#facc15';
        }
      }
      const ifvg = ip.ifvg || {};
      const ifvgEl = document.getElementById('precIfvgBadge');
      if (ifvgEl) {
        ifvgEl.textContent = ifvg.status && ifvg.status !== 'NONE'
          ? `${ifvg.status}${ifvg.in_zone ? ' [IN]' : ''}`
          : 'NONE';
        ifvgEl.style.color = ifvg.direction === 'BUY' ? '#10b981' : (ifvg.direction === 'SELL' ? '#f43f5e' : '#64748b');
        if (ifvg.low > 0) ifvgEl.title = `IFVG Zon: $${Number(ifvg.low).toFixed(2)}–$${Number(ifvg.high).toFixed(2)}`;
      }
      const bb = ip.breaker || {};
      const bbEl = document.getElementById('precBreakerBadge');
      if (bbEl) {
        bbEl.textContent = bb.status && bb.status !== 'NONE'
          ? `${bb.status}${bb.in_zone ? ' [IN]' : ''}`
          : 'NONE';
        bbEl.style.color = bb.direction === 'BUY' ? '#10b981' : (bb.direction === 'SELL' ? '#f43f5e' : '#64748b');
        if (bb.low > 0) bbEl.title = `Breaker Zon: $${Number(bb.low).toFixed(2)}–$${Number(bb.high).toFixed(2)}`;
      }
      const wy = ip.wyckoff || {};
      const wyEl = document.getElementById('precWyckoffBadge');
      if (wyEl) {
        wyEl.textContent = wy.phase || 'SCAN';
        wyEl.style.color = wy.direction === 'BUY' ? '#10b981' : (wy.direction === 'SELL' ? '#f43f5e' : '#94a3b8');
        if (wy.detail) wyEl.title = wy.detail;
      }
      const rd = ip.rsi_div || {};
      const rdEl = document.getElementById('precRsiDivBadge');
      if (rdEl) {
        rdEl.textContent = rd.status && rd.status !== 'NONE'
          ? `${rd.status} (+${rd.bonus_pts || 5})`
          : `RSI ${Number(rd.rsi || 50).toFixed(0)}`;
        rdEl.style.color = rd.direction === 'BUY' ? '#10b981' : (rd.direction === 'SELL' ? '#f43f5e' : '#64748b');
      }
    }

    // v185.0 Clean 1-Line Trader Formatter (zero emoji clutter, zero developer SNAKE_CASE, full detail on hover)
    const cleanTxt = (str) => String(str || '').replace(/[🚫❌⏳📈🔒✅✓✗⚡🎯🛡️]/g, '').replace(/\s+/g, ' ').trim();
    const prettyTag = (t) => String(t || '').replace(/_/g, ' ').toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
    const setRowTip = (rowId, tip) => { const r = document.getElementById(rowId); if (r && tip) r.title = tip; };

    // v141.0: Update ENGINE 1 Market Regime Row
    if (mr && mr.regime) {
      const rm = mr.metrics || {};
      const col = mr.color || '#94a3b8';
      const rBadge = document.getElementById('precRegimeBadge');
      if (rBadge) {
        rBadge.textContent = mr.regime;
        rBadge.style.color = col;
        rBadge.style.background = `${col}26`;
        rBadge.style.border = `1px solid ${col}`;
      }
      setEl('precRegimeReason', mr.reason || '--');
      setEl('precRegimeMetrics', `ADX ${rm.adx_h1 || 0} · EMA50 $${Number(rm.ema50 || 0).toFixed(0)} · EMA200 $${Number(rm.ema200 || 0).toFixed(0)} · ATR ${Number(rm.atr_expansion || 1).toFixed(2)}x`);
      setEl('precRegimeAllowed', (mr.allowed_strategies || []).slice(0, 2).map(prettyTag).join(', ') || 'Tiada');
      setEl('precRegimeBlocked', (mr.blocked_strategies || []).slice(0, 2).map(prettyTag).join(', ') || 'Tiada');
      setRowTip('precRegimeCard', `${mr.regime}\n${mr.reason || ''}\nAktif: ${(mr.allowed_strategies || []).join(', ')}\nSekat: ${(mr.blocked_strategies || []).join(', ')}`);
    }

    // v142.0: Update ENGINE 2 Quantitative OFI Row
    const ofi = s.ofi_state || pp.ofi_state;
    if (ofi && ofi.status) {
      const st = String(ofi.status).toUpperCase();
      const div = String(ofi.divergence || 'NONE').toUpperCase();
      const str = Number(ofi.strength || 0);
      let ofiCol = '#94a3b8';
      if (st === 'OFI DIVERGENCE') ofiCol = '#f59e0b';
      else if (st === 'OFI BUY PRESSURE') ofiCol = '#10b981';
      else if (st === 'OFI SELL PRESSURE') ofiCol = '#f43f5e';

      const stEl = document.getElementById('precOfiStatusBadge');
      if (stEl) {
        const shortSt = st.replace('OFI ', '').replace(' PRESSURE', '');
        stEl.textContent = div !== 'NONE' ? `${shortSt} (DIV)` : shortSt;
        stEl.style.color = ofiCol;
        stEl.style.background = `${ofiCol}24`;
        stEl.style.border = `1px solid ${ofiCol}`;
      }
      setEl('precOfiStrengthTxt', `${str}%`, ofiCol);

      const wins = ofi.windows || {};
      const w60 = Number(wins['60s'] || 0);
      const wEl = document.getElementById('precOfiWindows');
      if (wEl) {
        wEl.innerHTML = `<span style="color:${w60 >= 0.18 ? '#10b981' : (w60 <= -0.18 ? '#f43f5e' : '#cbd5e1')}; font-weight:800;">60s ${w60 >= 0 ? '+' : ''}${w60.toFixed(2)}</span>`;
      }

      const bk = ofi.book_events_60s || {};
      const ex = ofi.executions_60s || {};
      const dp = ofi.depth || {};
      const bbo = ofi.bbo || {};
      setEl('precOfiBookEvents', `Bid +${Number(bk.bid_additions_oz || 0).toFixed(1)}/-${Number(bk.bid_cancellations_oz || 0).toFixed(1)} | Ask +${Number(bk.ask_additions_oz || 0).toFixed(1)}/-${Number(bk.ask_cancellations_oz || 0).toFixed(1)}`);
      setEl('precOfiExecTape', `Buy ${Number(ex.market_buy_oz || 0).toFixed(2)}oz / Sell ${Number(ex.market_sell_oz || 0).toFixed(2)}oz`);
      setEl('precOfiDepthObi', `OBI ${Number(dp.obi_pct || 50).toFixed(0)}% · Depth ${Number(dp.market_depth_oz || 0).toFixed(0)}oz`);

      const imp = ofi.impact_study || {};
      const impEl = document.getElementById('precOfiImpactStudy');
      if (impEl) {
        impEl.textContent = Number(imp.samples || 0) > 0
          ? `Ketepatan 60s: ${imp.hit_rate_60s_pct}% (${imp.samples} sampel · Purata ${imp.avg_pips_60s >= 0 ? '+' : ''}${imp.avg_pips_60s}p)`
          : `Mengumpul sampel live (${imp.pending || 0} dinilai)...`;
      }
      setRowTip('precOfiCard', `${st} (${str}%)\n10s: ${Number(wins['10s'] || 0).toFixed(2)} | 30s: ${Number(wins['30s'] || 0).toFixed(2)} | 60s: ${w60.toFixed(2)} | 180s: ${Number(wins['180s'] || 0).toFixed(2)}\nOBI: ${Number(dp.obi_pct || 50).toFixed(1)}% | Depth: ${Number(dp.market_depth_oz || 0).toFixed(1)}oz | BBO Δ: ${Number(bbo.best_bid_change || 0).toFixed(2)}`);
    }

    // v143.0: Update ENGINE 3 VWAP Pullback Row
    const vpb = s.vwap_pullback_state || pp.vwap_pullback;
    if (vpb && vpb.stage) {
      const sig3 = String(vpb.signal || 'WAIT').toUpperCase();
      const tr3 = String(vpb.trend || 'NEUTRAL').toUpperCase();
      let col3 = '#94a3b8';
      if (sig3 === 'BUY') col3 = '#10b981';
      else if (sig3 === 'SELL') col3 = '#f43f5e';
      else if (vpb.stage === 'PULLBACK_WATCHLIST') col3 = '#f59e0b';
      else if (vpb.stage === 'REGIME_BLOCKED') col3 = '#f43f5e';

      const b3 = document.getElementById('precVwapSignalBadge');
      if (b3) {
        b3.textContent = sig3 !== 'WAIT' ? `${sig3} SAH` : (vpb.stage === 'REGIME_BLOCKED' ? 'BLOCKED' : 'WAIT');
        b3.style.color = col3;
        b3.style.background = `${col3}24`;
        b3.style.border = `1px solid ${col3}`;
      }
      setEl('precVwapStageTxt', String(vpb.stage || 'SCANNING').replace(/_/g, ' '), col3);
      setEl('precVwapScoreTxt', `${Number(vpb.score || 0)}/100`, Number(vpb.score || 0) >= 80 ? '#10b981' : '#f59e0b');
      setEl('precVwapLevelsTxt', `VWAP $${Number(vpb.vwap || 0).toFixed(2)} · EMA50 $${Number(vpb.ema50 || 0).toFixed(2)} · ${tr3}`);
      setEl('precVwapPbRej', vpb.pullback_detected ? `${vpb.pullback_target}` : 'Tiada Pullback');
      setEl('precVwapOfGate', cleanTxt(vpb.orderflow_detail || '--'));
      setEl('precVwapRiskPlan', '--');

      const acc3 = vpb.reasons_accepted || [];
      const blk3 = vpb.reasons_blocked || [];
      const shortR3 = sig3 !== 'WAIT'
        ? `SAH: ${cleanTxt(acc3[0] || 'VWAP Pullback')}`
        : (blk3.length ? cleanTxt(blk3[0]) : 'Memantau pullback ke VWAP/EMA50');
      const rEl3 = document.getElementById('precVwapReasonLine');
      if (rEl3) {
        rEl3.style.color = sig3 !== 'WAIT' ? '#10b981' : '#94a3b8';
        rEl3.textContent = shortR3;
      }
      setRowTip('precVwapPbCard', `VWAP $${Number(vpb.vwap || 0).toFixed(2)} | EMA50 $${Number(vpb.ema50 || 0).toFixed(2)} | EMA200 $${Number(vpb.ema200 || 0).toFixed(2)}\n${cleanTxt(blk3.join(' • ') || acc3.join(' • '))}`);
    }

    // v144.0: Update ENGINE 4 Structural Breakout Row
    const bo = s.structural_breakout_state || pp.structural_breakout;
    if (bo && bo.stage) {
      const sig4 = String(bo.signal || 'WAIT').toUpperCase();
      const stg4 = String(bo.stage || 'SCANNING').toUpperCase();
      let col4 = '#94a3b8';
      if (sig4 === 'BUY') col4 = '#10b981';
      else if (sig4 === 'SELL') col4 = '#f43f5e';
      else if (stg4 === 'FALSE_BREAKOUT_REJECTED') col4 = '#f43f5e';
      else if (stg4 === 'WAITING_RETEST') col4 = '#f59e0b';

      const b4 = document.getElementById('precBoSignalBadge');
      if (b4) {
        b4.textContent = sig4 !== 'WAIT' ? `${sig4} SAH` : (stg4 === 'FALSE_BREAKOUT_REJECTED' ? 'FAKEOUT' : 'WAIT');
        b4.style.color = col4;
        b4.style.background = `${col4}24`;
        b4.style.border = `1px solid ${col4}`;
      }
      setEl('precBoStageTxt', stg4.replace(/_/g, ' '), col4);
      setEl('precBoScoreTxt', `${Number(bo.score || 0)}/100`, Number(bo.score || 0) >= 80 ? '#10b981' : '#f59e0b');

      const lv = bo.levels || {};
      const fmtP4 = (v) => (Number(v || 0) > 100 ? `$${Number(v).toFixed(1)}` : '--');
      const actTxt = bo.active_level_name && bo.active_level_name !== 'NONE'
        ? `${prettyTag(bo.active_level_name)} $${Number(bo.active_level_price || 0).toFixed(2)} · Vol ${Number(bo.activity_ratio || 0).toFixed(1)}x`
        : `PDH/L ${fmtP4(lv.pdh)}/${fmtP4(lv.pdl)} · Lon ${fmtP4(lv.london_high)}/${fmtP4(lv.london_low)}`;
      setEl('precBoActiveLvlTxt', actTxt);
      setEl('precBoLevelsMap', '');
      setEl('precBoRetestOf', '');
      setEl('precBoPlanTxt', '');

      const acc4 = bo.reasons_accepted || [];
      const blk4 = bo.reasons_blocked || [];
      const shortR4 = sig4 !== 'WAIT'
        ? `SAH: ${cleanTxt(acc4[0] || 'Breakout Retest')}`
        : (blk4.length ? cleanTxt(blk4[0]) : 'Menunggu lilin tutup pecah zon');
      const rEl4 = document.getElementById('precBoReasonLine');
      if (rEl4) {
        rEl4.style.color = sig4 !== 'WAIT' ? '#10b981' : (bo.false_breakout_rejected ? '#f43f5e' : '#94a3b8');
        rEl4.textContent = shortR4;
      }
      setRowTip('precBreakoutCard', `PDH/L ${fmtP4(lv.pdh)}/${fmtP4(lv.pdl)} | PWH/L ${fmtP4(lv.pwh)}/${fmtP4(lv.pwl)} | Asia ${fmtP4(lv.asian_high)}/${fmtP4(lv.asian_low)} | Lon ${fmtP4(lv.london_high)}/${fmtP4(lv.london_low)}\n${cleanTxt(blk4.join(' • ') || acc4.join(' • '))}`);
    }

    // v145.0: Update ENGINE 5 Liquidity Absorption Row
    const la = s.liquidity_absorption_state || pp.liquidity_absorption;
    if (la && la.stage) {
      const sig5 = String(la.signal || 'WAIT').toUpperCase();
      const stg5 = String(la.stage || 'SCANNING').toUpperCase();
      let col5 = '#94a3b8';
      if (sig5 === 'BUY') col5 = '#10b981';
      else if (sig5 === 'SELL') col5 = '#f43f5e';
      else if (stg5 === 'ABSORPTION_FAILED') col5 = '#f43f5e';
      else if (stg5 === 'WAITING_STRUCTURE_CONFIRM') col5 = '#f59e0b';

      const b5 = document.getElementById('precAbsSignalBadge');
      if (b5) {
        b5.textContent = sig5 !== 'WAIT' ? `${sig5} SAH` : (stg5 === 'ABSORPTION_FAILED' ? 'FAILED' : 'WAIT');
        b5.style.color = col5;
        b5.style.background = `${col5}24`;
        b5.style.border = `1px solid ${col5}`;
      }
      setEl('precAbsStageTxt', stg5.replace(/_/g, ' '), col5);
      setEl('precAbsScoreTxt', `${Number(la.score || 0)}/100`, Number(la.score || 0) >= 80 ? '#10b981' : '#f59e0b');

      const srLabel = la.at_significant_sr ? `${prettyTag(la.sr_zone_name)} $${Number(la.sr_zone_price || 0).toFixed(2)}` : 'Tiada Zon S/R';
      setEl('precAbsSrTxt', `${srLabel} · Bukti ${Number(la.evidence_count || 0)}/2 · ${la.structure_confirmed ? 'Struktur SAH' : 'Tunggu Struktur'}`);

      const m5 = la.metrics || {};
      setEl('precAbsAggPas', '');
      setEl('precAbsMicro', '');
      setEl('precAbsPlanTxt', '');

      const acc5 = la.reasons_accepted || [];
      const blk5 = la.reasons_blocked || [];
      const shortR5 = sig5 !== 'WAIT'
        ? `SAH: ${cleanTxt(acc5[0] || 'Serapan Institusi')}`
        : (blk5.length ? cleanTxt(blk5[0]) : 'Memantau serapan kecairan di zon S/R');
      const rEl5 = document.getElementById('precAbsReasonLine');
      if (rEl5) {
        rEl5.style.color = sig5 !== 'WAIT' ? '#10b981' : (stg5 === 'ABSORPTION_FAILED' ? '#f43f5e' : '#94a3b8');
        rEl5.textContent = shortR5;
      }
      setRowTip('precAbsorptionCard', `Zon: ${srLabel} | Agg B/S: ${Number(m5.aggressive_buying_oz || 0).toFixed(1)}/${Number(m5.aggressive_selling_oz || 0).toFixed(1)}oz | Pasif B/A: ${Number(m5.passive_bid_oz || 0).toFixed(1)}/${Number(m5.passive_ask_oz || 0).toFixed(1)}oz\n${cleanTxt(blk5.join(' • ') || acc5.join(' • '))}`);
    }

    // v146.0: Update ENGINE 6 (Sweep), ENGINE 7 (News Shield), ENGINE 10 (Risk Gate)
    const swr = s.sweep_reversion_state || pp.sweep_reversion;
    if (swr && swr.stage) {
      const s6 = String(swr.signal || 'WAIT').toUpperCase();
      const c6 = s6 === 'BUY' ? '#10b981' : (s6 === 'SELL' ? '#f43f5e' : (swr.stage === 'REGIME_BLOCKED' ? '#64748b' : '#f59e0b'));
      const b6 = document.getElementById('precSweepBadge');
      if (b6) { b6.textContent = s6 !== 'WAIT' ? `${s6} SAH` : (swr.stage === 'REGIME_BLOCKED' ? 'LOCKED' : 'WAIT'); b6.style.color = c6; b6.style.background = `${c6}24`; }
      setEl('precSweepRange', `Julat $${Number(swr.range_low || 0).toFixed(1)}–$${Number(swr.range_high || 0).toFixed(1)} · EQH/L $${Number(swr.eqh || 0).toFixed(1)}/$${Number(swr.eql || 0).toFixed(1)}`);
      const d6 = cleanTxt((swr.reasons_blocked && swr.reasons_blocked.length) ? swr.reasons_blocked[0] : ((swr.reasons_accepted || [])[0] || swr.regime_gate));
      setEl('precSweepDetail', d6, s6 !== 'WAIT' ? '#10b981' : '#94a3b8');
      setRowTip('precSweepCard', d6);
    }

    const np7 = s.news_protection_state || pp.news_protection;
    if (np7 && np7.status) {
      const safe7 = Boolean(np7.execution_safe);
      const c7 = safe7 ? '#10b981' : '#f43f5e';
      const b7 = document.getElementById('precNewsProtBadge');
      if (b7) { b7.textContent = safe7 ? `SAFE (${np7.score_5 || 5}/5)` : 'BLOCKED'; b7.style.color = c7; b7.style.background = `${c7}24`; }
      setEl('precNewsProtMetrics', `Spread $${Number(np7.spread || 0).toFixed(2)} · ATR ${Number(np7.atr_expansion || 1).toFixed(2)}x · L2 ${Number(np7.l2_depth_oz || 0).toFixed(0)}oz`);
      const d7 = cleanTxt((np7.blocks && np7.blocks.length) ? np7.blocks[0] : (np7.next_event || 'Tiada berita USD berdekatan'));
      setEl('precNewsProtDetail', d7, safe7 ? '#94a3b8' : '#fda4af');
      setRowTip('precNewsProtCard', d7);
    }

    const rg10 = s.adaptive_risk_state || pp.risk_guard;
    if (rg10 && rg10.status) {
      const ok10 = Boolean(rg10.can_trade);
      const c10 = ok10 ? '#10b981' : '#f43f5e';
      const b10 = document.getElementById('precRiskBadge');
      if (b10) { b10.textContent = ok10 ? 'PERMITTED' : 'LOCKED'; b10.style.color = c10; b10.style.background = `${c10}24`; }
      setEl('precRiskMetrics', `Risiko ${Number(rg10.risk_per_trade_pct || 0.5).toFixed(1)}% (${Number(rg10.recommended_lots || 0.01).toFixed(2)}L) · Trade ${rg10.trades_today || 0}/${rg10.max_daily_trades || 3} · Streak ${rg10.consecutive_losses || 0}/${rg10.max_consecutive_losses || 2}`);
      const d10 = cleanTxt((rg10.blocks && rg10.blocks.length) ? rg10.blocks[0] : 'Auto-Trade Live dikunci (DEV)');
      setEl('precRiskDetail', d10, ok10 ? '#f59e0b' : '#fda4af');
      setRowTip('precRiskCard', d10);
    }

    // v150.0: Update SWING INSTITUTIONAL ENGINE (D1/H4 -> H1) Card
    const swg = s.swing_engine_state;
    if (swg && swg.stage) {
      const sSw = String(swg.signal || 'WAIT').toUpperCase();
      const cSw = sSw === 'BUY' ? '#10b981' : (sSw === 'SELL' ? '#f43f5e' : (swg.stage === 'VALUE_ZONE_WATCHLIST' ? '#facc15' : '#94a3b8'));
      const bSw = document.getElementById('precSwingBadge');
      if (bSw) {
        bSw.textContent = sSw !== 'WAIT' ? `SWING ${sSw}` : 'WAIT';
        bSw.style.color = cSw;
        bSw.style.background = `${cSw}24`;
        bSw.style.border = `1px solid ${cSw}`;
      }
      const cardSw = document.getElementById('precSwingCard');
      if (cardSw) cardSw.style.borderColor = `${cSw}66`;
      setEl('precSwingStageTxt', String(swg.stage || 'SCANNING').replace(/_/g, ' '), cSw);
      setEl('precSwingScoreTxt', `${Number(swg.score || 0)}/100`, Number(swg.score || 0) >= 75 ? '#34d399' : '#facc15');
      setEl('precSwingMacroTxt', `D1: ${swg.d1_bias || '--'} | H4: ${swg.h4_bias || '--'} (${swg.h4_structure || '--'}) | EMA50/200: $${Number(swg.h4_ema50 || 0).toFixed(1)}/$${Number(swg.h4_ema200 || 0).toFixed(1)} | ATR4: $${Number(swg.h4_atr || 0).toFixed(1)}`);
      setEl('precSwingZonePat', `${swg.value_zone || 'Tiada Zon'} • ${swg.candle_pattern || 'NONE'}${swg.candle_of_confirmed ? ' ★OF✓' : ''}`, swg.at_value_zone ? '#34d399' : '#cbd5e1');
      const swPlan = Number(swg.entry || 0) > 100
        ? `Ent $${Number(swg.entry).toFixed(1)} | SL $${Number(swg.sl).toFixed(1)} (${Number(swg.sl_pips || 0).toFixed(0)}p) | TP2 $${Number(swg.tp2).toFixed(1)} (1:${Number(swg.rr || 0).toFixed(1)}) | TP3 $${Number(swg.tp3).toFixed(1)}`
        : 'Menunggu keselarasan D1/H4 + Zon Nilai HTF';
      setEl('precSwingPlanTxt', swPlan);
      const rSw = document.getElementById('precSwingReasonLine');
      if (rSw) {
        const aSw = swg.reasons_accepted || [];
        const kSw = swg.reasons_blocked || [];
        rSw.style.color = sSw !== 'WAIT' ? '#34d399' : '#94a3b8';
        rSw.textContent = sSw !== 'WAIT' ? `SAH: ${aSw.join(' · ')} | ${swg.invalidation_rule || ''}` : ((kSw.length ? kSw.join(' · ') : aSw.join(' · ')) || 'Memantau Swing D1/H4...');
      }
      if (!this._swingBtLoaded) {
        const paneP2 = document.getElementById('tabPanePrecision');
        if (paneP2 && paneP2.style.display !== 'none') {
          this._swingBtLoaded = true;
          fetch('/api/swing').then(r => r.json()).then(d => {
            const bt = d && d.backtest_2yr && d.backtest_2yr.full_sample_10_7p;
            if (bt) {
              setEl('precSwingBtTxt', `${bt.trades} tr | WR ${bt.win_rate_pct}% | PF ${bt.profit_factor} | Net ${bt.net_pips >= 0 ? '+' : ''}${bt.net_pips}p (${bt.net_r >= 0 ? '+' : ''}${bt.net_r}R)`, Number(bt.net_pips) >= 0 ? '#34d399' : '#f87171');
            }
          }).catch(() => { this._swingBtLoaded = false; });
        }
      }
    }

    // v181.0 Update Confluence Visual Meter Bar (#precConfBarFill)
    const confBarEl = document.getElementById('precConfBarFill');
    if (confBarEl) {
      const cVal = Math.max(0, Math.min(100, Number(pp.confidence || 0)));
      confBarEl.style.width = `${cVal}%`;
      confBarEl.style.background = cVal >= 80 ? '#10b981' : (cVal >= 55 ? '#f59e0b' : (cVal >= 35 ? '#38bdf8' : '#475569'));
    }

    // v182.0 Update AI Precision SNR Sniper (H1/H4/D1) row in Quant Telemetry Matrix
    const asn = s.ai_snr_sniper_state || null;
    if (asn) {
      const asnSig = String(asn.signal || 'NONE').toUpperCase();
      const asnStg = String(asn.stage || 'SCANNING').toUpperCase();
      const badgeTxt = (asnSig === 'BUY' || asnSig === 'SELL') ? `${asnSig} SAH` : (asn.in_zone ? 'IN ZONE' : 'SCAN');
      const badgeCol = asnSig === 'BUY' ? '#10b981' : (asnSig === 'SELL' ? '#f43f5e' : (asn.in_zone ? '#f59e0b' : '#94a3b8'));
      const bEl = document.getElementById('precSnrSniperBadge');
      if (bEl) { bEl.textContent = badgeTxt; bEl.style.color = badgeCol; }
      setEl('precSnrSniperScore', `${asn.score || 0}/100`, (asn.score || 0) >= 88 ? '#10b981' : '#f59e0b');
      const zTxt = asn.in_zone ? `AKTIF: ${asn.active_zone_label || '--'}` : `RES: ${asn.nearest_res || '--'} | SUP: ${asn.nearest_sup || '--'}`;
      setEl('precSnrSniperZone', zTxt, asn.in_zone ? '#facc15' : '#cbd5e1');
      setEl('precSnrSniperRej', `Rejection: ${asn.rejection_type || 'MENUNGGU'} | OF: ${(asn.of_tags || []).join(' ') || '0/3'}`, asnStg.includes('CONFIRMED') ? '#10b981' : '#94a3b8');
      setEl('precSnrSniperDetail', asn.detail || 'Memantau zon SNR H1, H4, dan D1...', asnStg.includes('BROKEN') ? '#f43f5e' : '#94a3b8');
    }

    // Engine 9 additional explicit fields (v183.0: stale 11 Dec Engine 11 table removed; clean WAIT zone/inval)
    setEl('precActiveStratTxt', `STRAT: ${pp.active_strategy_name || 'HYBRID PRECISION'}`, '#38bdf8');
    const dq = String(pp.data_quality || 'LIVE VERIFIED');
    const sessNote = pp.session_quality_note ? ` · ${pp.session_quality_note}` : '';
    setEl('precDataQualTxt', `DATA: ${dq}${sessNote}`, dq.includes('UNAVAILABLE') ? '#f43f5e' : '#10b981');
    setEl('precEntryZoneVal', hasActiveTrade ? (pp.entry_zone || '--') : 'Menunggu setup sah...');
    setEl('precInvCondVal', hasActiveTrade ? (pp.invalidation_conditions || '--') : '--');
    const ofiIn = String(pp.ofi_status || 'DATA UNAVAILABLE');
    setEl('precOfiInline', ofiIn, ofiIn.includes('BUY') ? '#34d399' : (ofiIn.includes('SELL') ? '#f87171' : (ofiIn.includes('UNAVAILABLE') ? '#f59e0b' : '#cbd5e1')));

    // ENGINE 8 Exact 100-Point Scoring Breakdown (15+15+10+15+15+15+10+5 = 100)
    const bd = pp.breakdown || {};
    const scoreItems = [
      ['REGIME/H1', bd.regime_h1_trend ?? bd.h1_trend ?? 0, 15],
      ['BRK / MSS', bd.breakout_mss ?? bd.m5_mss ?? 0, 15],
      ['VWAP/EMA', bd.vwap_ema ?? 0, 10],
      ['OFI BOOK', bd.ofi ?? 0, 15],
      ['FP / CVD', bd.footprint_cvd ?? bd.footprint_delta ?? 0, 15],
      ['BM ABSORB', bd.bookmap_absorption ?? bd.bookmap ?? 0, 15],
      ['SWP/RET', bd.sweep_retest ?? bd.m15_liquidity ?? 0, 10],
      ['NEWS/SPD', bd.news_spread_vol ?? bd.market_conditions ?? 0, 5],
    ];
    const gridEl = document.getElementById('precScoreGrid');
    if (gridEl) {
      gridEl.innerHTML = scoreItems.map(([lbl, v, mx]) => {
        const pct = Math.min(100, Math.round((v / mx) * 100));
        const barCol = pct >= 70 ? '#10b981' : (pct >= 40 ? '#f59e0b' : '#475569');
        return `<div style="background:#070b14; border:1px solid #1e293b; border-radius:4px; padding:4px 7px;">
          <div style="display:flex; justify-content:space-between; color:#64748b; margin-bottom:3px; font-size:8.4px; letter-spacing:0.3px;"><span>${lbl}</span><strong style="color:${barCol};">${v}/${mx}</strong></div>
          <div style="height:3px; background:#1e293b; border-radius:2px; overflow:hidden;"><div style="width:${pct}%; height:100%; background:${barCol};"></div></div>
        </div>`;
      }).join('');
    }

    const esc = (str) => String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const accEl = document.getElementById('precAcceptedList');
    if (accEl) {
      const acc = pp.accepted_reasons || [];
      accEl.innerHTML = acc.length ? acc.map(r => `<li>${esc(r)}</li>`).join('') : '<li style="color:#64748b;">No confluences confirmed yet.</li>';
    }
    const rejEl = document.getElementById('precRejectedList');
    if (rejEl) {
      const rej = pp.rejected_reasons || [];
      rejEl.innerHTML = rej.length ? rej.map(r => `<li>${esc(r)}</li>`).join('') : '<li style="color:#34d399;">All critical institutional gates passed!</li>';
    }
  }

  _renderCandleAiHud(s, pp) {
    const hudBar = document.getElementById('csAiPrecisionBar');
    if (!hudBar || hudBar.style.display === 'none' || !pp) return;

    const setHud = (id, txt, col, bg) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.textContent = txt;
      if (col) el.style.color = col;
      if (bg) el.style.background = bg;
    };

    // Row 1: Main AI Precision Intraday Signal + Swing Signal
    const sig = String(pp.signal || 'WAIT').toUpperCase();
    const conf = Number(pp.confidence || 0);
    const grade = String(pp.grade || 'NO TRADE');
    const sigCol = sig === 'BUY' ? '#00e676' : (sig === 'SELL' ? '#ff5252' : '#e2e8f0');
    const sigBg = sig === 'BUY' ? 'rgba(0,230,118,0.22)' : (sig === 'SELL' ? 'rgba(255,82,82,0.22)' : 'rgba(148,163,184,0.2)');
    setHud('hudAiSignal', sig === 'WAIT' ? `WAIT (${grade})` : `${sig} ${grade}`, sigCol, sigBg);
    setHud('hudAiScore', `${conf}/100`, conf >= 90 ? '#00e676' : (conf >= 80 ? '#38bdf8' : (conf >= 70 ? '#fbbf24' : '#94a3b8')));

    if (sig === 'BUY' || sig === 'SELL') {
      const ent = Number(pp.entry || 0) > 100 ? `$${Number(pp.entry).toFixed(1)}` : '--';
      const sl = Number(pp.stop_loss || 0) > 100 ? `$${Number(pp.stop_loss).toFixed(1)}` : '--';
      const tp2 = Number(pp.tp2 || 0) > 100 ? `$${Number(pp.tp2).toFixed(1)}` : '--';
      setHud('hudAiPlan', `${pp.active_strategy_name || 'AI'} • Ent ${ent} | SL ${sl} | TP2 ${tp2}`, sigCol);
    } else {
      const firstRej = (pp.rejected_reasons && pp.rejected_reasons.length) ? pp.rejected_reasons[0] : 'Menunggu konfluens lengkap';
      const shortRej = String(firstRej).length > 58 ? `${String(firstRej).slice(0, 56)}…` : String(firstRej);
      setHud('hudAiPlan', shortRej, '#94a3b8');
    }

    const swg = s.swing_engine_state || s.swing_engine || null;
    if (swg) {
      const sSw = String(swg.signal || 'WAIT').toUpperCase();
      const scSw = Number(swg.score || 0);
      const swCol = sSw === 'BUY' ? '#00e676' : (sSw === 'SELL' ? '#ff5252' : (swg.stage === 'VALUE_ZONE_WATCHLIST' ? '#facc15' : '#e2e8f0'));
      const swBg = sSw === 'BUY' ? 'rgba(0,230,118,0.22)' : (sSw === 'SELL' ? 'rgba(255,82,82,0.22)' : 'rgba(148,163,184,0.18)');
      setHud('hudSwingSignal', `${sSw} (${scSw}/100)`, swCol, swBg);
      const swMacro = sSw !== 'WAIT'
        ? `Ent $${Number(swg.entry || 0).toFixed(1)} | SL ${Number(swg.sl_pips || 0).toFixed(0)}p | R:R 1:${Number(swg.rr || 2.5).toFixed(1)}`
        : `D1 ${swg.d1_bias || '--'} / H4 ${swg.h4_bias || '--'}${swg.at_value_zone ? ' • Di Zon Nilai' : ''}`;
      setHud('hudSwingMacro', swMacro, sSw !== 'WAIT' ? swCol : '#cbd5e1');
    }

    // Row 2: All Engines 1–10 + Doji 3-Step in Simple Readable Chips
    const mr = s.market_regime || pp.market_regime || {};
    const regName = String(mr.regime || mr.regime_code || 'SIDEWAYS');
    setHud('hudRegime', regName, mr.color || '#facc15');

    const ofi = s.ofi_state || pp.ofi_state || {};
    const ofiSt = String(ofi.status || pp.ofi_status || 'OFI NEUTRAL');
    const ofiStr = Number(ofi.strength || 0);
    const ofiCol = ofiSt.includes('BUY') ? '#34d399' : (ofiSt.includes('SELL') ? '#f87171' : (ofiSt.includes('UNAVAILABLE') ? '#f59e0b' : '#cbd5e1'));
    setHud('hudOfi', ofiSt.includes('UNAVAILABLE') ? 'DATA N/A' : `${ofiSt}${ofiStr > 0 ? ` (${ofiStr}%)` : ''}`, ofiCol);

    const vpb = s.vwap_pullback || pp.vwap_pullback || {};
    const vSig = String(vpb.signal || 'WAIT').toUpperCase();
    const vTxt = vSig !== 'WAIT' ? `${vSig} PULLBACK` : (vpb.pullback_detected ? `PULLBACK (${vpb.trend || '--'})` : `WAIT (${vpb.trend || '--'})`);
    setHud('hudVwap', vTxt, vSig === 'BUY' ? '#34d399' : (vSig === 'SELL' ? '#f87171' : '#cbd5e1'));

    const bo = s.structural_breakout || pp.structural_breakout || {};
    const boSig = String(bo.signal || 'WAIT').toUpperCase();
    const boLbl = bo.active_level_name && bo.active_level_name !== 'NONE' ? bo.active_level_name : '';
    const boTxt = boSig !== 'WAIT' ? `${boSig} ${boLbl}`.trim() : (boLbl ? `WATCH ${boLbl}` : 'WAIT');
    setHud('hudBreakout', boTxt, boSig === 'BUY' ? '#34d399' : (boSig === 'SELL' ? '#f87171' : '#cbd5e1'));

    const la = s.liquidity_absorption || pp.liquidity_absorption || {};
    const laSig = String(la.signal || 'WAIT').toUpperCase();
    const laStg = String(la.stage || 'SCANNING');
    const laTxt = laSig !== 'WAIT' ? `${laSig} ABSORB` : (laStg !== 'SCANNING' ? laStg.replace(/_/g, ' ') : 'WAIT');
    setHud('hudAbsorption', laTxt, laSig === 'BUY' ? '#34d399' : (laSig === 'SELL' ? '#f87171' : '#cbd5e1'));

    const swr = s.sweep_reversion || pp.sweep_reversion || {};
    const swrSig = String(swr.signal || 'WAIT').toUpperCase();
    const swrTxt = swrSig !== 'WAIT' ? `${swrSig} ${swr.sweep_type || 'SWEEP'}` : (swr.stage && swr.stage !== 'REGIME_BLOCKED' && swr.stage !== 'SCANNING' ? swr.stage : 'WAIT');
    setHud('hudSweep', swrTxt, swrSig === 'BUY' ? '#34d399' : (swrSig === 'SELL' ? '#f87171' : '#94a3b8'));

    const dj = s.doji_origin_state || null;
    if (dj) {
      const djSig = String(dj.signal || 'WAIT').toUpperCase();
      const djStg = String(dj.stage || 'SCANNING');
      const zCnt = Array.isArray(dj.active_zones) ? dj.active_zones.length : 0;
      let djTxt = zCnt > 0 ? `STEP 1 (${zCnt} ZON)` : 'WAIT';
      let djCol = zCnt > 0 ? '#38bdf8' : '#94a3b8';
      if (djSig === 'BUY' || djSig === 'SELL') {
        djTxt = `${djSig} 3-STEP (${dj.score || 85})`;
        djCol = djSig === 'BUY' ? '#00e676' : '#ff5252';
      } else if (djStg === 'STEP3_WATCH_RETRACE') {
        djTxt = `STEP 3 M1 BO (${dj.direction || ''})`;
        djCol = '#facc15';
      } else if (djStg === 'STEP2_M5_REJECT') {
        djTxt = `STEP 2 M5 REJ (${dj.direction || ''})`;
        djCol = '#fbbf24';
      }
      setHud('hudDojiOrigin', djTxt, djCol);
    }

    const cta = s.cta_squeeze_state || null;
    if (cta) {
      const cSig = String(cta.signal || 'WAIT').toUpperCase();
      let cTxt = cta.squeeze_active ? `SQUEEZE (${Number(cta.squeeze_ratio || 0.8).toFixed(2)}×)` : `WAIT (${Number(cta.squeeze_ratio || 1.0).toFixed(2)}×)`;
      let cCol = cta.squeeze_active ? '#facc15' : '#94a3b8';
      if (cSig === 'BUY' || cSig === 'SELL') {
        cTxt = `${cSig} BREAKOUT (${cta.score || 85})`;
        cCol = cSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudCtaSqueeze', cTxt, cCol);
    }

    const dstMeta = s.session_dst || {};
    const nysb = s.ny_silver_bullet_state || null;
    if (nysb) {
      const nSig = String(nysb.signal || 'WAIT').toUpperCase();
      const nyWinLbl = dstMeta.ny_sb_myt_label || (dstMeta.us_dst ? '9PM-12AM EDT' : '10PM-1AM EST');
      let nTxt = !nysb.in_window ? `STANDBY (${nyWinLbl})` : (nysb.active_fvg ? `NY FVG (${nysb.direction || ''})` : 'NY ACTIVE');
      let nCol = !nysb.in_window ? '#64748b' : (nysb.active_fvg ? '#38bdf8' : '#cbd5e1');
      if (nSig === 'BUY' || nSig === 'SELL') {
        nTxt = `${nSig} NY FVG (${nysb.score || 95})`;
        nCol = nSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudNySilverBullet', nTxt, nCol);
    }

    const wkb = s.weekly_breakout_state || null;
    if (wkb) {
      const wSig = String(wkb.signal || 'WAIT').toUpperCase();
      const wStg = String(wkb.stage || 'SCANNING');
      let wTxt = wStg === 'NEAR_PWH_WATCH' ? `NEAR PWH ($${Number(wkb.pwh || 0).toFixed(0)})` : (wStg === 'NEAR_PWL_WATCH' ? `NEAR PWL ($${Number(wkb.pwl || 0).toFixed(0)})` : 'IN RANGE');
      let wCol = (wStg === 'NEAR_PWH_WATCH' || wStg === 'NEAR_PWL_WATCH') ? '#facc15' : '#94a3b8';
      if (wSig === 'BUY' || wSig === 'SELL') {
        wTxt = `${wSig} ${wSig === 'BUY' ? 'PWH' : 'PWL'} (${wkb.score || 95})`;
        wCol = wSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudWeeklyBo', wTxt, wCol);
    }

    const pdhBo = s.pdh_pdl_breakout_state || null;
    if (pdhBo) {
      const pSig = String(pdhBo.signal || 'WAIT').toUpperCase();
      const pStg = String(pdhBo.stage || 'SCANNING');
      let pTxt = pStg === 'WEEKEND_STANDBY' ? 'WEEKEND' : (pStg === 'NEAR_PDH_WATCH' ? `NEAR PDH ($${Number(pdhBo.pdh || 0).toFixed(0)})` : (pStg === 'NEAR_PDL_WATCH' ? `NEAR PDL ($${Number(pdhBo.pdl || 0).toFixed(0)})` : 'IN RANGE'));
      let pCol = (pStg === 'NEAR_PDH_WATCH' || pStg === 'NEAR_PDL_WATCH') ? '#facc15' : '#94a3b8';
      if (pSig === 'BUY' || pSig === 'SELL') {
        pTxt = `${pSig} ${pSig === 'BUY' ? 'PDH' : 'PDL'} (${pdhBo.score || 95})`;
        pCol = pSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudPdhBo', pTxt, pCol);
    }

    const asb = s.asian_box_breakout_state || null;
    if (asb) {
      const aSig = String(asb.signal || 'WAIT').toUpperCase();
      const aStg = String(asb.stage || 'SCANNING');
      const aWinLbl = dstMeta.uk_dst ? '3PM-12AM' : '4PM-1AM';
      let aTxt = !asb.in_window ? (aStg === 'BUILDING_ASIAN_BOX' ? 'BUILDING BOX' : `STANDBY (${aWinLbl})`) : (aStg === 'NEAR_ASIAN_H' ? `NEAR ASIA H ($${Number(asb.asian_high || 0).toFixed(0)})` : (aStg === 'NEAR_ASIAN_L' ? `NEAR ASIA L ($${Number(asb.asian_low || 0).toFixed(0)})` : 'LDN/NY WATCH'));
      let aCol = !asb.in_window ? '#64748b' : ((aStg === 'NEAR_ASIAN_H' || aStg === 'NEAR_ASIAN_L') ? '#38bdf8' : '#cbd5e1');
      if (aSig === 'BUY' || aSig === 'SELL') {
        aTxt = `${aSig} ASIA (${asb.score || 95})`;
        aCol = aSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudAsianBo', aTxt, aCol);
    }

    const snd = s.snd_rbr_dbd_state || null;
    if (snd) {
      const sSig = String(snd.signal || 'WAIT').toUpperCase();
      const sStg = String(snd.stage || 'SCANNING');
      const az = snd.active_zone || null;
      const lTag = snd.liq_tag ? `+${snd.liq_tag}` : '';
      const zTf = snd.zone_tf || (az && az.tf) || 'H1';
      const cDem = (snd.fresh_rbr_count || 0) + (snd.fresh_dbr_count || 0);
      const cSup = (snd.fresh_dbd_count || 0) + (snd.fresh_rbd_count || 0);
      const isNear = sStg.startsWith('NEAR_') && az;
      let sTxt = sStg === 'NO_LIQUIDITY_FILTER' ? `BLOCKED ${snd.kind || 'SND'} (NO LIQ)`
        : (isNear ? `NEAR ${az.kind || 'SND'} ${zTf} ($${Number(az.hi || az.lo || 0).toFixed(0)})`
        : ((cDem || cSup) ? `${snd.fresh_rbr_count || 0}RBR·${snd.fresh_dbr_count || 0}DBR | ${snd.fresh_dbd_count || 0}DBD·${snd.fresh_rbd_count || 0}RBD` : 'SCANNING'));
      let sCol = sStg === 'NO_LIQUIDITY_FILTER' ? '#f59e0b' : (isNear ? '#facc15' : '#94a3b8');
      if (sSig === 'BUY' || sSig === 'SELL') {
        sTxt = `${sSig} ${snd.kind || (sSig === 'BUY' ? 'RBR' : 'DBD')}${lTag} ${zTf} (${snd.score || 95})`;
        sCol = sSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudSndRbrDbd', sTxt, sCol);
    }

    const mob = s.marubozu_ob_state || null;
    if (mob) {
      const mSig = String(mob.signal || 'WAIT').toUpperCase();
      const mStg = String(mob.stage || 'SCANNING');
      const brP = Math.round(Number(mob.body_ratio || 0) * 100);
      let mTxt = mStg === 'DISPLACEMENT_BUILDING' ? `BUILDING (${brP}%)` : `SCANNING (${brP}%)`;
      let mCol = mStg === 'DISPLACEMENT_BUILDING' ? '#facc15' : '#94a3b8';
      if (mSig === 'BUY' || mSig === 'SELL') {
        mTxt = `${mSig} MARU ${brP}% (${mob.score || 95})`;
        mCol = mSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudMarubozuOb', mTxt, mCol);
    }

    const mf1 = s.ma_fractal_h1_state || null;
    const mf4 = s.ma_fractal_h4_state || null;
    if (mf1 || mf4) {
      const s1 = String((mf1 && mf1.signal) || 'WAIT').toUpperCase();
      const s4 = String((mf4 && mf4.signal) || 'WAIT').toUpperCase();
      let fTxt = `H1 ${mf1 && mf1.bounce_ok ? 'BOUNCE' : (mf1 && mf1.stage === 'LOW_ADX_FILTERED' ? `ADX<22` : 'SCAN')} • H4 ${mf4 && mf4.bounce_ok ? 'BOUNCE' : 'SCAN'}`;
      let fCol = (mf1 && mf1.bounce_ok) || (mf4 && mf4.bounce_ok) ? '#facc15' : '#94a3b8';
      if (s4 === 'BUY' || s4 === 'SELL') {
        fTxt = `H4 ${s4} (${mf4.score || 95})`;
        fCol = s4 === 'BUY' ? '#00e676' : '#ff5252';
      } else if (s1 === 'BUY' || s1 === 'SELL') {
        fTxt = `H1 ${s1} (${mf1.score || 95})`;
        fCol = s1 === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudMaFractal', fTxt, fCol);
    }

    const vp1 = s.vp_escape_h1_state || null;
    const vp4 = s.vp_escape_h4_state || null;
    if (vp1 || vp4) {
      const v1 = String((vp1 && vp1.signal) || 'WAIT').toUpperCase();
      const v4 = String((vp4 && vp4.signal) || 'WAIT').toUpperCase();
      const st1 = String((vp1 && vp1.stage) || '');
      const st4 = String((vp4 && vp4.stage) || '');
      const outVa = st1 === 'OUTSIDE_VA_WATCH' || st4 === 'OUTSIDE_VA_WATCH' || st1 === 'MACD_FILTERED' || st1.startsWith('VPE_') || st4.startsWith('VPE_');
      let vTxt = outVa ? (st1 === 'MACD_FILTERED' ? 'MACD FILTER' : 'OUTSIDE VA') : 'IN VA';
      let vCol = outVa ? '#facc15' : '#94a3b8';
      if (v4 === 'BUY' || v4 === 'SELL') {
        vTxt = `H4 ${v4} (${vp4.score || 95})`;
        vCol = v4 === 'BUY' ? '#00e676' : '#ff5252';
      } else if (v1 === 'BUY' || v1 === 'SELL') {
        vTxt = `H1 ${v1} (${vp1.score || 95})`;
        vCol = v1 === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudVpEscape', vTxt, vCol);
    }

    const o9 = s.orb_9am_myt_state || null;
    if (o9) {
      const o9Sig = String(o9.signal || 'WAIT').toUpperCase();
      const o9St = String(o9.stage || 'STANDBY_OUTSIDE_9AM_MYT');
      let o9Txt = o9St === 'BUILDING_9AM_BOX' ? 'BINA KOTAK' : (o9.in_window ? 'AKTIF (SCAN)' : 'STANDBY');
      let o9Col = o9St === 'BUILDING_9AM_BOX' ? '#facc15' : (o9.in_window ? '#38bdf8' : '#94a3b8');
      if (o9Sig === 'BUY' || o9Sig === 'SELL') {
        o9Txt = `${o9Sig}${o9.shanghai_impulse ? ' ⚡' : ''} (${o9.score || 95})`;
        o9Col = o9Sig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudOrb9Am', o9Txt, o9Col);
    }

    const ste = s.stoch_ema_h1_state || null;
    if (ste) {
      const stSig = String(ste.signal || 'WAIT').toUpperCase();
      const stStg = String(ste.stage || 'SCANNING');
      const kVal = Math.round(Number(ste.stoch_k || 50));
      let stTxt = stStg === 'OVERSOLD_WATCH' ? `OS K${kVal}` : (stStg === 'OVERBOUGHT_WATCH' ? `OB K${kVal}` : `K${kVal}`);
      let stCol = (stStg === 'OVERSOLD_WATCH' || stStg === 'OVERBOUGHT_WATCH') ? '#facc15' : '#94a3b8';
      if (stSig === 'BUY' || stSig === 'SELL') {
        stTxt = `${stSig} K${kVal} (${ste.score || 95})`;
        stCol = stSig === 'BUY' ? '#00e676' : '#ff5252';
      }
      setHud('hudStochEma', stTxt, stCol);
    }

    const sop = s.sop_gringgo_mtf_state || null;
    if (sop) {
      const sopSig = String(sop.signal || 'NONE').toUpperCase();
      const sopSum = String(sop.hud_summary || 'H1✗ M15✗ M5-OF✗');
      let sopCol = (sop.l1_ok && sop.l2_ok) ? '#facc15' : '#94a3b8';
      if (sopSig === 'BUY') sopCol = '#00e676';
      else if (sopSig === 'SELL') sopCol = '#ff5252';
      setHud('hudSopMtf', sopSum, sopCol);
      const sopWrap = document.getElementById('hudSopMtfWrap');
      if (sopWrap) {
        sopWrap.title = `SOP GRINGGO MTF (${sop.score || 0}/100)\nL1: ${sop.l1_detail || '-'}\nL2: ${sop.l2_detail || '-'}\nL3: ${sop.l3_detail || '-'}\nL4: ${sop.l4_detail || '-'}`;
      }
    }

    const asnHud = s.ai_snr_sniper_state || null;
    if (asnHud) {
      const aSig = String(asnHud.signal || 'NONE').toUpperCase();
      let aCol = asnHud.in_zone ? '#facc15' : '#94a3b8';
      if (aSig === 'BUY') aCol = '#00e676';
      else if (aSig === 'SELL') aCol = '#ff5252';
      setHud('hudAiSnrSniper', String(asnHud.hud_summary || 'SCAN H1/H4/D1'), aCol);
      const aWrap = document.getElementById('hudAiSnrSniperWrap');
      if (aWrap) {
        aWrap.title = `AI PRECISION SNR SNIPER (${asnHud.score || 0}/100)\n${asnHud.detail || ''}\nRES: ${asnHud.nearest_res || '--'}\nSUP: ${asnHud.nearest_sup || '--'}`;
      }
    }

    // v186.0 Smart Gold Champions Aggregator: ONLY show active/near strategies in 1 crisp chip (zero 11x STANDBY clutter!)
    const champActive = [];
    let champCol = '#94a3b8';
    const addCh = (label, isLiveSig) => {
      champActive.push(label);
      if (isLiveSig) champCol = '#10b981';
      else if (champCol === '#94a3b8') champCol = '#facc15';
    };
    if (cta) {
      const sg = String(cta.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`CTA ${sg}`, true);
      else if (cta.squeeze_active) addCh(`CTA SQZ`);
    }
    if (nysb) {
      const sg = String(nysb.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`NYSB ${sg}`, true);
      else if (nysb.in_window && nysb.active_fvg) addCh(`NYSB FVG`);
    }
    if (wkb) {
      const sg = String(wkb.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`WKB ${sg}`, true);
      else if (String(wkb.stage || '').includes('NEAR_')) addCh(`NEAR ${String(wkb.stage).includes('PWH') ? 'PWH' : 'PWL'}`);
    }
    if (pdhBo) {
      const sg = String(pdhBo.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`PDH/L ${sg}`, true);
      else if (String(pdhBo.stage || '').includes('NEAR_')) addCh(`NEAR ${String(pdhBo.stage).includes('PDH') ? 'PDH' : 'PDL'}`);
    }
    if (asb) {
      const sg = String(asb.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`ASIA ${sg}`, true);
      else if (asb.in_window && String(asb.stage || '').includes('NEAR_ASIAN_')) addCh(`ASIA ${String(asb.stage).endsWith('H') ? 'H' : 'L'}`);
    }
    const chO9 = s.orb_9am_myt_state || null;
    if (chO9) {
      const sg = String(chO9.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`ORB9 ${sg}`, true);
      else if (chO9.in_window) addCh(`ORB9 LIVE`);
    }
    if (snd) {
      const sg = String(snd.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`SND ${sg}`, true);
      else if (String(snd.stage || '').includes('NEAR_')) addCh(`NEAR ${String(snd.stage).includes('RBR') ? 'RBR' : 'DBD'}`);
    }
    const chMob = s.marubozu_ob_state || null;
    if (chMob && (chMob.signal === 'BUY' || chMob.signal === 'SELL')) addCh(`MARU ${chMob.signal}`, true);
    const chMf1 = s.ma_fractal_h1_state || null;
    const chMf4 = s.ma_fractal_h4_state || null;
    if (chMf1 && (chMf1.signal === 'BUY' || chMf1.signal === 'SELL')) addCh(`MAF1 ${chMf1.signal}`, true);
    else if (chMf4 && (chMf4.signal === 'BUY' || chMf4.signal === 'SELL')) addCh(`MAF4 ${chMf4.signal}`, true);
    else if (chMf4 && String(chMf4.stage || '').includes('BOUNCE')) addCh(`MAF4 BOUNCE`);
    const chVp1 = s.vp_escape_h1_state || null;
    const chVp4 = s.vp_escape_h4_state || null;
    if (chVp1 && (chVp1.signal === 'BUY' || chVp1.signal === 'SELL')) addCh(`VP1 ${chVp1.signal}`, true);
    else if (chVp4 && (chVp4.signal === 'BUY' || chVp4.signal === 'SELL')) addCh(`VP4 ${chVp4.signal}`, true);
    const chSte = s.stoch_ema_h1_state || null;
    if (chSte) {
      const sg = String(chSte.signal || 'WAIT').toUpperCase();
      if (sg === 'BUY' || sg === 'SELL') addCh(`STOCH ${sg}`, true);
      else if (String(chSte.stage || '').includes('WATCH')) addCh(`STOCH ${String(chSte.stage).includes('OVERBOUGHT') ? 'OB' : 'OS'}`);
    }
    setHud('hudChampionsActive', champActive.length ? champActive.slice(0, 3).join(' · ') : '11/11 SCAN', champCol);
    const chWrap = document.getElementById('hudChampionsActiveWrap');
    if (chWrap) chWrap.title = champActive.length ? `Strategi Aktif/Hampir:\n${champActive.join(' · ')}` : 'Kesemua 11 Gold Champions sedang mengimbas (tiada setup hampir buat masa ini)';

    // v174.0: Honest Data Feed Badge + Live Macro DXY/US10Y + Auto-DST Session Clock
    if (s.data_feed_badge) {
      const dfEl = document.getElementById('txtDataFeedBadge');
      const dfWrap = document.getElementById('dataFeedBadge');
      if (dfEl) dfEl.textContent = `📡 ${s.data_feed_badge.label || 'SPOT + EXCH VOL'}`;
      if (dfWrap && s.data_feed_badge.volume_type) {
        dfWrap.title = `Sumber Data Telus: ${s.data_feed_badge.volume_type} (COMEX Verified: ${s.data_feed_badge.comex_verified ? 'YA' : 'TIDAK'})`;
      }
    }
    const my = s.macro_yields || null;
    if (my && my.data_ok && (my.dxy || my.us10y)) {
      const dxyT = my.dxy ? `DXY ${Number(my.dxy).toFixed(2)} (${my.dxy_chg_pct >= 0 ? '+' : ''}${Number(my.dxy_chg_pct || 0).toFixed(2)}%)` : '';
      const tnxT = my.us10y ? `10Y ${Number(my.us10y).toFixed(2)}%` : '';
      const myCol = String(my.gold_bias || '').includes('BUY') || String(my.gold_bias || '').includes('BULLISH')
        ? '#34d399'
        : (String(my.gold_bias || '').includes('SELL') || String(my.gold_bias || '').includes('BEARISH') ? '#f87171' : '#cbd5e1');
      setHud('hudMacroYields', [dxyT, tnxT].filter(Boolean).join(' • '), myCol);
    } else {
      setHud('hudMacroYields', 'LOADING...', '#94a3b8');
    }
    const dst = s.session_dst || null;
    if (dst && dst.summary) {
      setHud('hudSessionDst', `${dst.summary} (${dst.ny_time || '--'} NY)`, '#7dd3fc');
    }

    const fpTxt = String(pp.footprint || 'NEUTRAL').replace('POSITIVE DELTA', '+DELTA').replace('NEGATIVE DELTA', '-DELTA').replace('NEUTRAL DELTA', 'NEUTRAL');
    const cvdTxt = String(pp.cvd || 'FLAT');
    const fpCol = fpTxt.includes('+DELTA') ? '#34d399' : (fpTxt.includes('-DELTA') ? '#f87171' : '#cbd5e1');
    setHud('hudFootprint', `${fpTxt} • ${cvdTxt}`, fpCol);

    const np7 = s.news_protection || pp.news_protection || {};
    const safe7 = np7.execution_safe !== false;
    const sp7 = Number(np7.spread || s.spread || 0.5).toFixed(2);
    const newsTxt = safe7 ? `SAFE ($${sp7})` : `BLOCKED${np7.active_event ? `: ${String(np7.active_event).slice(0, 14)}` : ''}`;
    setHud('hudNews', newsTxt, safe7 ? '#34d399' : '#f87171');

    const rg10 = s.adaptive_risk || pp.risk_guard || {};
    const can10 = rg10.can_trade !== false;
    const tr10 = `${rg10.trades_today ?? 0}/${rg10.max_daily_trades ?? 3}`;
    const lot10 = rg10.recommended_lots ? ` • ${Number(rg10.recommended_lots).toFixed(2)}L` : '';
    setHud('hudRisk', can10 ? `SAFE (${tr10}${lot10})` : `LOCKED (${tr10})`, can10 ? '#34d399' : '#f87171');
  }

  _updateConfluenceDashboard(s) {
    if (!s) return;
    const lastPrice = s.last_price || s.ask || s.bid || 0;
    const dpoc = (s.session_vp && s.session_vp.dpoc) ? s.session_vp.dpoc : (lastPrice - 2.5);
    const cvd = s.cvd || 0;
    const isBullCvd = cvd >= 0;

    // Evaluate 4 Sensors
    // Sensor 1: Bookmap (DOM Resting Limits, Icebergs, Spoofs)
    const rawBids = (s.order_book && s.order_book.bids) || {};
    const rawAsks = (s.order_book && s.order_book.asks) || {};
    const bidVals = Array.isArray(rawBids) ? rawBids : Object.values(rawBids);
    const askVals = Array.isArray(rawAsks) ? rawAsks : Object.values(rawAsks);
    const totalBidVol = bidVals.slice(0, 10).reduce((acc, b) => acc + (typeof b === 'number' ? b : (b.volume || 1)), 0);
    const totalAskVol = askVals.slice(0, 10).reduce((acc, a) => acc + (typeof a === 'number' ? a : (a.volume || 1)), 0);
    const hasIceberg = s.icebergs && s.icebergs.length > 0;
    const s1Pass = totalBidVol >= totalAskVol * 0.85 || hasIceberg;

    // Sensor 2: ClusterDelta (Cluster POC, Net Delta Flow)
    const s2Pass = isBullCvd || (lastPrice >= dpoc - 1.0);

    // Sensor 3: Footprint (Imbalances, Intra-candle absorption)
    const candles = s.candles || [];
    const lastC = candles[candles.length - 1];
    const prevC = candles[candles.length - 2];
    const hasBullDelta = lastC && (lastC.delta || 0) > 0;
    const s3Pass = hasBullDelta || (prevC && (prevC.delta || 0) > 0) || (lastC && (lastC.close >= lastC.open));

    // Sensor 4: Candle Price Action (EMA Trend, Session Level Retest)
    const s4Pass = lastPrice >= dpoc || (s.sessions && lastPrice >= s.sessions.asian_low);

    // Compute Quad Score
    const score = (s1Pass ? 1 : 0) + (s2Pass ? 1 : 0) + (s3Pass ? 1 : 0) + (s4Pass ? 1 : 0);

    // Update Launcher Button Text in toolbar
    const btnOpenDash = document.getElementById('btnOpenConfluenceDash');
    if (btnOpenDash) {
      btnOpenDash.innerHTML = `<span>🎯</span> DASHBOARD (${score}/4 ${score >= 3 ? 'A+' : 'A'})`;
      btnOpenDash.style.borderColor = score >= 3 ? '#00e676' : '#ffd60a';
      btnOpenDash.style.color = score >= 3 ? '#00e676' : '#ffd60a';
    }

    // Only update internal modal DOM if modal is currently open
    const modal = document.getElementById('confluenceDashModal');
    if (!modal || modal.style.display !== 'flex') return;

    // DOM Elements update
    const gaugeSummary = document.getElementById('dashGaugeSummary');
    if (gaugeSummary) {
      const colMap = { 4: '#00e676', 3: '#38bdf8', 2: '#f59e0b', 1: '#ff3366', 0: '#94a3b8' };
      const gradeMap = { 4: '4/4 SEPAKAT (100% A+ PRIME)', 3: '3/4 SEPAKAT (75% A VALID)', 2: '2/4 (50% WATCHLIST)', 1: '1/4 (25% LEMAH)', 0: '0/4 NEUTRAL' };
      gaugeSummary.textContent = gradeMap[score] || '4/4 SEPAKAT (100%)';
      gaugeSummary.style.color = colMap[score] || '#00e676';
    }

    // Update 4 Blocks
    const updateBlock = (id, pass, label) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.style.background = pass ? 'rgba(0,230,118,0.18)' : 'rgba(239,68,68,0.18)';
      el.style.borderColor = pass ? '#00e676' : '#ef4444';
      el.style.color = pass ? '#00e676' : '#f87171';
      el.innerHTML = `${label}<br><b style="font-size:11px;">${pass ? 'LULUS ✅' : 'GAGAL ❌'}</b>`;
    };
    updateBlock('gaugeMod1', s1Pass, '🗺️ 1. Bookmap');
    updateBlock('gaugeMod2', s2Pass, '📊 2. Cluster');
    updateBlock('gaugeMod3', s3Pass, '👣 3. Footprint');
    updateBlock('gaugeMod4', s4Pass, '🕯️ 4. Candle');

    // Update Status Texts
    const updateSensorStat = (id, pass) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.textContent = pass ? 'LULUS (BULLISH) ✅' : 'TIDAK SEHALUAN ⚠️';
      el.style.color = pass ? '#00e676' : '#f59e0b';
    };
    updateSensorStat('statSensor1', s1Pass);
    updateSensorStat('statSensor2', s2Pass);
    updateSensorStat('statSensor3', s3Pass);
    updateSensorStat('statSensor4', s4Pass);

    // Dynamic Price Levels for Signal
    const entryLow = (lastPrice - 2.8).toFixed(2);
    const entryHigh = (lastPrice - 1.2).toFixed(2);
    const slVal = (lastPrice - 5.5).toFixed(2);
    const tp1Val = (lastPrice + 6.5).toFixed(2);
    const tp2Val = (lastPrice + 12.0).toFixed(2);

    const elEntry = document.getElementById('dashValEntry');
    const elSL = document.getElementById('dashValSL');
    const elTP1 = document.getElementById('dashValTP1');
    const elTP2 = document.getElementById('dashValTP2');
    if (elEntry) elEntry.textContent = `$${entryLow} - $${entryHigh}`;
    if (elSL) elSL.textContent = `$${slVal}`;
    if (elTP1) elTP1.textContent = `$${tp1Val}`;
    if (elTP2) elTP2.textContent = `$${tp2Val}`;

    const dashDomBids = document.getElementById('dashDomBids');
    if (dashDomBids) dashDomBids.textContent = `Resting Bids Wall $${(lastPrice - 1.8).toFixed(2)} (${totalBidVol.toFixed(0)} Lots) bersedia menyerap jualan.`;

    const dashClusterPoc = document.getElementById('dashClusterPoc');
    if (dashClusterPoc) dashClusterPoc.textContent = `$${dpoc.toFixed(2)} (Zon volum lelongan sesi)`;

    const dashClusterDelta = document.getElementById('dashClusterDelta');
    if (dashClusterDelta) dashClusterDelta.textContent = `${cvd >= 0 ? '+' : ''}${cvd.toFixed(1)}L (${cvd >= 0 ? 'Dominan Belian Bersih' : 'Tekanan Jualan Bersih'})`;
  }

  async sendTrade(action, customLot = null) {
    const lot = customLot || (parseFloat(this.inputLot ? this.inputLot.value : this.selectedLot) || 0.05);
    const slPips = parseFloat(this.inputSL ? this.inputSL.value : 30) || 30;
    const tpPips = parseFloat(this.inputTP ? this.inputTP.value : 60) || 60;
    try {
      const res = await fetch('/api/trade', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: action,
          volume: lot,
          sl_pips: slPips,
          tp_pips: tpPips
        })
      });
      const data = await res.json();
      if (data.status === 'success') {
        this.showToast(`✅ ${data.message}`);
      } else {
        this.showToast(`❌ ${data.message || 'Order ditolak'}`);
      }
    } catch (err) {
      this.showToast('Trade error: ' + err.message);
    }
  }

  _calculateRiskLot(riskPct) {
    const equity = (this.latestSnapshot && this.latestSnapshot.account) ? (this.latestSnapshot.account.equity || 101741.82) : 101741.82;
    const slPips = parseFloat(this.inputSL.value) || 30.0;
    // For Gold: 1 Pip = $0.10 per oz. 1 Standard Lot = 100 oz -> $10.00 loss per pip per lot
    const riskAmount = equity * (riskPct / 100.0);
    const lossPerLot = slPips * 10.0;
    let lot = 0.01;
    if (lossPerLot > 0) {
      lot = Math.max(0.01, Math.min(50.0, Math.round((riskAmount / lossPerLot) * 100) / 100));
    }
    this.selectedLot = lot;
    this.inputLot.value = lot.toFixed(2);
    const feedback = document.getElementById('riskCalcFeedback');
    if (feedback) {
      feedback.textContent = `${riskPct}% = $${riskAmount.toFixed(0)} (${lot.toFixed(2)} Lot)`;
    }
    this._updateRRPreview();
    this.showToast(`Auto-Lot dikira: ${lot.toFixed(2)} Lot (${riskPct}% = $${riskAmount.toFixed(0)})`);
  }

  _updateRRPreview() {
    const lot = parseFloat(this.inputLot ? this.inputLot.value : this.selectedLot) || 0.01;
    const slPips = parseFloat(this.inputSL ? this.inputSL.value : 30) || 30;
    const tpPips = parseFloat(this.inputTP ? this.inputTP.value : 60) || 60;
    const rr = slPips > 0 ? (tpPips / slPips) : 0;

    // On XAUUSD, 1 pip ($0.10 move) = $10 per 1.00 lot
    const riskUsd = lot * slPips * 10.0;
    const rewardUsd = lot * tpPips * 10.0;

    const elInputRR = document.getElementById('inputRR');
    const elRiskUsd = document.getElementById('txtRiskUsd');
    const elRewardUsd = document.getElementById('txtRewardUsd');
    const elRRBadge = document.getElementById('txtRRBadge');

    if (elInputRR) elInputRR.value = `1 : ${rr.toFixed(1)}`;
    if (elRiskUsd) elRiskUsd.textContent = `-$${riskUsd.toFixed(2)} (${slPips}p)`;
    if (elRewardUsd) elRewardUsd.textContent = `+$${rewardUsd.toFixed(2)} (${tpPips}p)`;
    if (elRRBadge) elRRBadge.textContent = `1 : ${rr.toFixed(1)} R:R`;
  }

  toggleBottomDock(collapse) {
    // v136.0: Signal-OFF users can still open bottom dock for NEWS tab (auto-redirects from signals -> news)
    if (!collapse && this.userAllowSignals === false && (!this.activeDockTab || this.activeDockTab === 'signals')) {
      this.activeDockTab = 'news';
      this.switchDockTab('news', false);
    }
    this.isDockCollapsed = collapse;
    const ws = document.querySelector('.main-workspace');
    if (ws) {
      ws.classList.toggle('dock-collapsed', this.isDockCollapsed);
    }
    if (this.isDockCollapsed) {
      this._stopNewsCountdownTicker();
    } else if (this.activeDockTab === 'news') {
      this._startNewsCountdownTicker();
    }
    if (this.btnToggleDock) {
      this.btnToggleDock.textContent = this.isDockCollapsed ? '▲' : '▼';
    }
    setTimeout(() => {
      window.dispatchEvent(new Event('resize'));
    }, 60);
    setTimeout(() => {
      window.dispatchEvent(new Event('resize'));
    }, 220);
  }

  async executeFromDOM(action, clickedPrice) {
    const volume = parseFloat(this.inputLot ? this.inputLot.value : this.selectedLot) || 0.01;
    this.showToast(`⚡ 1-Klik DOM ${action} (${volume.toFixed(2)} Lot) dipilih pada paras $${Number(clickedPrice).toFixed(2)}...`);
    await this.sendTrade(action);
  }

  async moveSingleBE(ticket) {
    try {
      const res = await fetch('/api/breakeven', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket: parseInt(ticket) })
      });
      const data = await res.json();
      this.showToast(data.message || `SL #${ticket} dipindahkan ke BE`);
    } catch (e) {
      this.showToast('Ralat Breakeven: ' + e.message);
    }
  }

  async partialCloseSingle(ticket, ratio = 0.5) {
    try {
      const res = await fetch('/api/partial_close', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticket: parseInt(ticket), ratio: ratio })
      });
      const data = await res.json();
      this.showToast(data.message || `Posisi #${ticket} ditutup separuh`);
    } catch (e) {
      this.showToast('Ralat Tutup Separuh: ' + e.message);
    }
  }

  _renderPositions(positions) {
    if (!this.positionsTableBody) return;
    const badge = document.getElementById('posBadge');
    if (badge) badge.textContent = positions.length;

    if (positions.length === 0) {
      this.positionsTableBody.innerHTML = '<tr><td colspan="8" style="text-align:center; color:var(--text-dark); padding:16px;">Tiada posisi aktif. Buat order pertama anda!</td></tr>';
      return;
    }

    let html = '';
    for (const p of positions) {
      const isBuy = p.type === 'BUY';
      const profit = p.profit || 0;
      const profitClass = profit >= 0 ? 'profit-pos' : 'profit-neg';

      html += `
        <tr>
          <td>#${p.ticket}</td>
          <td><b>${p.symbol}</b></td>
          <td class="${isBuy ? 'pos-type-buy' : 'pos-type-sell'}">${p.type}</td>
          <td>${p.volume.toFixed(2)}</td>
          <td>${p.open_price.toFixed(2)}</td>
          <td>${p.current_price ? p.current_price.toFixed(2) : '-'}</td>
          <td class="${profitClass}">${profit >= 0 ? '+' : ''}$${profit.toFixed(2)}</td>
          <td>
            <button class="btn-sm-action btn-be" onclick="app.moveSingleBE(${p.ticket})" title="Gerakkan SL ke paras Entry Breakeven">BE</button>
            <button class="btn-sm-action btn-partial" onclick="app.partialCloseSingle(${p.ticket}, 0.5)" title="Tutup 50% Lot">½ 50%</button>
            <button class="btn-close-sm" onclick="app.closeSinglePosition(${p.ticket})" title="Tutup Posisi">✕</button>
          </td>
        </tr>
      `;
    }
    this.positionsTableBody.innerHTML = html;
  }

  formatTime12h(dateOrMs, includeSeconds = true) {
    if (!dateOrMs) return '--:--:--';
    const d = dateOrMs instanceof Date ? dateOrMs : new Date(dateOrMs);
    if (isNaN(d.getTime())) return String(dateOrMs);
    return d.toLocaleTimeString('en-US', {
      hour: '2-digit',
      minute: '2-digit',
      second: includeSeconds ? '2-digit' : undefined,
      hour12: true
    });
  }

  _renderTape(trades) {
    return; // v128.5 + v131.0: Tape module permanently removed (zero tick CPU waste)
  }

  _detectInsights(s) {
    return; // v132.0: Legacy Insights code purged cleanly
  }

  showToast(msg) {
    const container = document.getElementById('toastContainer');
    if (!container) return;
    // Prevent stacking: Keep max 1 toast at any time
    container.innerHTML = '';
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.innerHTML = `<span>⚡</span> <span>${msg}</span>`;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transition = 'opacity 0.4s';
      setTimeout(() => toast.remove(), 400);
    }, 2800);
  }

  _initSopDashboardControls() {
    try {
      const btnOpen = document.getElementById('btnOpenSopDash');
      const btnClose = document.getElementById('btnCloseSopDash');
      const modal = document.getElementById('sopDashModal');

      if (btnOpen && modal) {
        btnOpen.addEventListener('click', () => {
          const isShown = modal.style.display === 'flex';
          modal.style.display = isShown ? 'none' : 'flex';
          if (!isShown && this.latestSnapshot) {
            this._updateSopDashboard(this.latestSnapshot);
          }
        });
      }

      if (btnClose && modal) {
        btnClose.addEventListener('click', () => {
          modal.style.display = 'none';
        });
      }

      const btnGoBm = document.getElementById('btnSopGoBookmap');
      if (btnGoBm) {
        btnGoBm.addEventListener('click', () => {
          this.setView('bookmap');
          this.showToast('Langkah 1: Mod Bookmap diaktifkan. Imbas dinding jerung.');
        });
      }

      const btnGoFp = document.getElementById('btnSopGoFootprint');
      if (btnGoFp) {
        btnGoFp.addEventListener('click', () => {
          this.setView('footprint');
          this.showToast('Langkah 2: Mod Footprint diaktifkan. Periksa penyerapan & ketidakseimbangan.');
        });
      }

      const btnGoSplit = document.getElementById('btnSopGoSplit');
      if (btnGoSplit) {
        btnGoSplit.addEventListener('click', () => {
          this.setView('bookmap');
          if (modal) modal.style.display = 'none';
          this.showToast('Langkah 3: Mod Paparan Berkembar (Split View) diaktifkan!');
        });
      }
    } catch (e) {
      console.warn('[SOP Controls Init Error]', e);
    }
  }

  _updateSopDashboard(snapshot) {
    if (!snapshot) return;
    const modal = document.getElementById('sopDashModal');
    if (!modal || modal.style.display !== 'flex') return;

    const curPrice = snapshot.last_price || snapshot.bid || 0;
    if (curPrice <= 0) return;

    // 1. Evaluate Step 1 (Nearest Whale Resting Liquidity Wall >= 25L)
    let nearestWallPrice = 0;
    let maxWallVol = 0;
    let minDistance = 999999;
    let wallSide = 'bid';

    const ob = snapshot.order_book || {};
    if (ob.bids && typeof ob.bids === 'object') {
      for (const [bpStr, bvol] of Object.entries(ob.bids)) {
        const bp = parseFloat(bpStr);
        const vol = parseFloat(bvol) || 0;
        if (vol >= 25.0) {
          const dist = Math.abs(curPrice - bp);
          if (dist < minDistance) {
            minDistance = dist;
            nearestWallPrice = bp;
            maxWallVol = vol;
            wallSide = 'bid';
          }
        }
      }
    }
    if (ob.asks && typeof ob.asks === 'object') {
      for (const [apStr, avol] of Object.entries(ob.asks)) {
        const ap = parseFloat(apStr);
        const vol = parseFloat(avol) || 0;
        if (vol >= 25.0) {
          const dist = Math.abs(curPrice - ap);
          if (dist < minDistance) {
            minDistance = dist;
            nearestWallPrice = ap;
            maxWallVol = vol;
            wallSide = 'ask';
          }
        }
      }
    }

    const elWallVal = document.getElementById('sopNearestWallVal');
    const elDistVal = document.getElementById('sopWallDistanceVal');
    const elStep1Badge = document.getElementById('sopStep1Badge');

    if (nearestWallPrice > 0 && minDistance < 9999) {
      const pips = (minDistance * 10).toFixed(0);
      const dirIco = wallSide === 'bid' ? '🟢 BID' : '🔴 ASK';
      if (elWallVal) elWallVal.innerHTML = `${dirIco} $${nearestWallPrice.toFixed(2)} (${maxWallVol.toFixed(0)}L)`;
      if (elDistVal) elDistVal.textContent = `${pips} pips (${minDistance.toFixed(2)}$)`;

      if (minDistance <= 0.80) {
        if (elStep1Badge) {
          elStep1Badge.textContent = 'RAPAT DINDING ✅';
          elStep1Badge.style.background = 'rgba(0,230,118,0.2)';
          elStep1Badge.style.color = '#00e676';
          elStep1Badge.style.borderColor = '#00e676';
        }
      } else {
        if (elStep1Badge) {
          elStep1Badge.textContent = 'MENGHAMPIRI';
          elStep1Badge.style.background = 'rgba(56,189,248,0.2)';
          elStep1Badge.style.color = '#38bdf8';
          elStep1Badge.style.borderColor = '#38bdf8';
        }
      }
    } else {
      if (elWallVal) elWallVal.textContent = 'Dinding biasa (<25L)';
      if (elDistVal) elDistVal.textContent = '--';
    }

    // 2. Evaluate Step 2 (Footprint Confirmation: Absorption, Stacked Imb, Trapped)
    let hasAbsorption = false;
    let hasStacked = false;
    let hasTrapped = false;

    if (Array.isArray(snapshot.icebergs) && snapshot.icebergs.length > 0) {
      hasAbsorption = snapshot.icebergs.some(ic => Math.abs((ic.price || 0) - curPrice) <= 1.20);
    }
    if (Array.isArray(snapshot.trapped_traders) && snapshot.trapped_traders.length > 0) {
      hasTrapped = snapshot.trapped_traders.some(tr => Math.abs((tr.price || 0) - curPrice) <= 1.20);
    }
    if (this.footprint && Array.isArray(this.footprint.allCandles) && this.footprint.allCandles.length > 0) {
      const latestC = this.footprint.allCandles[this.footprint.allCandles.length - 1];
      if (latestC && (latestC._absorptionHigh || latestC._absorptionLow)) hasAbsorption = true;
    }

    const elAbsVal = document.getElementById('sopStatusAbsorbVal');
    const elStackedVal = document.getElementById('sopStatusStackedVal');
    const elTrappedVal = document.getElementById('sopStatusTrappedVal');
    const elStep2Badge = document.getElementById('sopStep2Badge');

    if (elAbsVal) {
      elAbsVal.innerHTML = hasAbsorption ? '<span style="color:#00e676;">AKTIF ✅</span>' : '<span style="color:#94a3b8;">Menunggu ⏳</span>';
    }
    if (elStackedVal) {
      elStackedVal.innerHTML = hasStacked ? '<span style="color:#00e676;">AKTIF ✅</span>' : '<span style="color:#94a3b8;">Menunggu ⏳</span>';
    }
    if (elTrappedVal) {
      elTrappedVal.innerHTML = hasTrapped ? '<span style="color:#00e676;">AKTIF ✅</span>' : '<span style="color:#94a3b8;">Menunggu ⏳</span>';
    }

    const triggersCount = (hasAbsorption ? 1 : 0) + (hasStacked ? 1 : 0) + (hasTrapped ? 1 : 0);
    if (elStep2Badge) {
      if (triggersCount > 0) {
        elStep2Badge.textContent = 'SAH KONFLUENS ✅';
        elStep2Badge.style.background = 'rgba(0,230,118,0.2)';
        elStep2Badge.style.color = '#00e676';
        elStep2Badge.style.borderColor = '#00e676';
      } else {
        elStep2Badge.textContent = 'MENUNGGU';
        elStep2Badge.style.background = 'rgba(16,185,129,0.2)';
        elStep2Badge.style.color = '#34d399';
        elStep2Badge.style.borderColor = '#10b981';
      }
    }
  }

  _startRenderLoop() {
    const loop = () => {
      requestAnimationFrame(loop);
      try {
        if (this.latestSnapshot) {
          if (this.bookmap && (this.currentView === 'bookmap' || this.currentView === 'split')) {
            try { this.bookmap.render(this.latestSnapshot); } catch (e) { console.error('[Bookmap Render]', e); }
          }
          if (this.footprint && (this.currentView === 'footprint' || this.currentView === 'clusterdelta' || this.currentView === 'candlestick' || this.currentView === 'split')) {
            try { this.footprint.render(this.latestSnapshot); } catch (e) { console.error('[Footprint Render]', e); }
          }
          try { this._updateSopDashboard(this.latestSnapshot); } catch (e) { console.error('[SOP Dashboard]', e); }
          if (this.domManager) {
            try { this.domManager.render(this.latestSnapshot); } catch (e) { console.error('[DOM Render]', e); }
          }
        }
      } catch (err) {
        console.error('[Render Loop Fatal]', err);
      }
    };
    requestAnimationFrame(loop);
  }

  async _prefetchAllTimeframesBundle(force = false) {
    if (this._tfBundleInFlight) return;
    const nowMs = Date.now();
    if (!force && this._lastTfBundleTs && (nowMs - this._lastTfBundleTs) < 90000) return;
    this._tfBundleInFlight = true;
    try {
      const res = await fetch('/api/history_bundle?limit=150');
      if (!res.ok) return;
      const data = await res.json();
      const tfs = data && data.timeframes;
      if (!tfs || typeof tfs !== 'object') return;
      if (!this._tfCandleCache) this._tfCandleCache = {};
      const stamp = Date.now();
      for (const [tfKey, bars] of Object.entries(tfs)) {
        if (!Array.isArray(bars) || bars.length === 0) continue;
        const tfU = String(tfKey).toUpperCase();
        const existing = this._tfCandleCache[tfU];
        // Never downgrade a fresh full-cluster cache to lite OHLC if existing is still current!
        const newLastT = Number(bars[bars.length - 1].time || 0);
        const oldLastT = (existing && Array.isArray(existing.candles) && existing.candles.length > 0)
          ? Number(existing.candles[existing.candles.length - 1].time || 0) : 0;
        if (existing && existing.hasClusters && oldLastT >= newLastT && (stamp - existing.ts) < 120000) {
          continue;
        }
        this._tfCandleCache[tfU] = { ts: stamp, candles: bars, hasClusters: false };
      }
      this._lastTfBundleTs = stamp;
    } catch (e) {
      // Silent background prefetch — never disturb UI
    } finally {
      this._tfBundleInFlight = false;
    }
  }

  async loadHistoricalCandles(tf) {
    const activeTf = String(tf || this.currentTimeframe || 'M1').toUpperCase();
    const mySeq = ++this._tfSwitchSeq;
    const ttlMap = { M1: 20000, M5: 45000, M12: 75000, M15: 90000, M30: 120000, H1: 240000, H4: 360000, H8: 360000, D1: 480000 };
    const ttlMs = ttlMap[activeTf] || 90000;
    const nowMs = Date.now();
    const needsClusters = (this.currentView === 'footprint' || this.currentView === 'clusterdelta');

    const applyCandles = (bars) => {
      if (!Array.isArray(bars) || bars.length === 0) return;
      // Patch live market price onto the latest candle immediately so cached TF switches are 100% real-time!
      const liveP = Number((this.latestSnapshot && (this.latestSnapshot.last_price || this.latestSnapshot.bid)) || 0);
      if (liveP > 100) {
        const lastB = { ...bars[bars.length - 1] };
        lastB.close = liveP;
        if (liveP > lastB.high) lastB.high = liveP;
        if (liveP < lastB.low) lastB.low = liveP;
        bars = [...bars.slice(0, -1), lastB];
      }
      if (this.footprint) this.footprint.setHistoricalCandles(bars);
      if (this.bookmap && typeof this.bookmap.setHistoricalCandles === 'function') {
        this.bookmap.setHistoricalCandles(bars);
      }
      if (window.tradingViewChartManager) window.tradingViewChartManager.setHistoricalData(bars);
      this._updateReplayHUD();
      // v139.1: Render ONLY the currently visible module (eliminates hidden-canvas overhead & double-render!)
      if (this.latestSnapshot) {
        const curV = this.currentView;
        if (this.bookmap && (curV === 'bookmap' || curV === 'split')) {
          try { this.bookmap.render(this.latestSnapshot); } catch (e) {}
        }
        if (this.footprint && curV !== 'bookmap') {
          try { this.footprint.render(this.latestSnapshot); } catch (e) {}
        }
      }
    };

    // 1. INSTANT (< 3ms) Browser RAM Cache Hit + Smart 1-Bar Rollover (still 100% blocks overnight >=2-bar stale gaps!)
    const tfSecMapJS = { M1: 60, M5: 300, M12: 720, M15: 900, M30: 1800, H1: 3600, H4: 14400, H8: 28800, D1: 86400 };
    const tfSecNow = tfSecMapJS[activeTf] || 3600;
    const curBucketSec = Math.floor(Date.now() / 1000 / tfSecNow) * tfSecNow;
    const cached = this._tfCandleCache && this._tfCandleCache[activeTf];
    if (cached && Array.isArray(cached.candles) && cached.candles.length > 0) {
      const lastCachedTs = Number(cached.candles[cached.candles.length - 1].time || 0);
      const barsBehind = Math.floor((curBucketSec - lastCachedTs) / tfSecNow);
      if (barsBehind <= 0) {
        applyCandles(cached.candles);
        if ((nowMs - cached.ts) < ttlMs && (!needsClusters || cached.hasClusters)) {
          return; // 0ms network wait! Instant TradingView-speed TF switch!
        }
      } else if (barsBehind === 1) {
        // Just crossed into the brand-new candle period: immediately roll over a live bar (<3ms) while silently syncing!
        const liveP = Number((this.latestSnapshot && (this.latestSnapshot.last_price || this.latestSnapshot.bid)) || 0);
        if (liveP > 100) {
          const rolled = [...cached.candles, {
            time: curBucketSec, open: liveP, high: liveP, low: liveP, close: liveP,
            volume: 10.0, buy_vol: 5.0, sell_vol: 5.0, delta: 0.0, poc: liveP, clusters: {}
          }];
          applyCandles(rolled);
        } else {
          applyCandles(cached.candles);
        }
      }
      // If barsBehind >= 2 (e.g. overnight wake from sleep): skip stale paint & fetch clean continuous bars from server!
    }

    // 2. Abort any older in-flight TF fetch (prevents rapid-click race conditions!)
    if (this._tfFetchController) {
      try { this._tfFetchController.abort(); } catch (e) {}
    }
    const ctrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    this._tfFetchController = ctrl;

    try {
      const fetchOpts = ctrl ? { signal: ctrl.signal } : {};
      const liteFlag = needsClusters ? 0 : 1;
      const reqLim = (activeTf === 'M1') ? 480 : 180;
      const res = await fetch(`/api/history?limit=${reqLim}&tf=${activeTf}&lite=${liteFlag}`, fetchOpts);
      if (!res.ok) return;
      const data = await res.json();
      if (data && Array.isArray(data.candles) && data.candles.length > 0) {
        const newestTs = Number(data.candles[data.candles.length - 1].time || 0);
        if (!this._tfCandleCache) this._tfCandleCache = {};
        if (newestTs >= curBucketSec) {
          this._tfCandleCache[activeTf] = { ts: Date.now(), candles: data.candles, hasClusters: !liteFlag };
        }
        // Only paint if user hasn't already switched to another timeframe!
        if (mySeq === this._tfSwitchSeq && String(this.currentTimeframe || 'M1').toUpperCase() === activeTf) {
          applyCandles(data.candles);
        }
      }
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      console.warn('[History] Error loading candles:', e);
    }
  }

  toggleReplayMode() {
    if (!this.footprint) return;
    if (this.footprint.isReplayMode) {
      this.exitReplayMode();
    } else {
      this.enterReplayMode();
    }
  }

  enterReplayMode(targetIndex) {
    if (!this.footprint) return;
    if (this.currentView === 'bookmap') {
      this.setView('candlestick');
    }
    this.footprint.enterReplayMode(targetIndex);
    const player = document.getElementById('replayPlayerBar');
    if (player) player.style.display = 'flex';
    const btn = document.getElementById('btnToggleReplay');
    if (btn) {
      btn.classList.add('active');
      btn.style.background = '#4f46e5';
      btn.style.color = '#ffffff';
    }
    this.showToast('⏪ Mod Replay Backtest diaktifkan! Tekan [▶ PLAY] atau [⏭] untuk uji lilin lepas.');
    this._updateReplayHUD();
  }

  exitReplayMode() {
    if (!this.footprint) return;
    this.footprint.exitReplayMode();
    const player = document.getElementById('replayPlayerBar');
    if (player) player.style.display = 'none';
    const btn = document.getElementById('btnToggleReplay');
    if (btn) {
      btn.classList.remove('active');
      btn.style.background = '#1e1b4b';
      btn.style.color = '#c7d2fe';
    }
    this.showToast('✅ Kembali ke pasaran LIVE.');
  }

  _updateReplayHUD() {
    if (!this.footprint) return;
    const fp = this.footprint;
    const totalBars = fp.allCandles ? fp.allCandles.length : 0;
    const currentIdx = fp.replayIndex || 0;
    const currentBar = (fp.allCandles && currentIdx > 0) ? fp.allCandles[currentIdx - 1] : null;

    const elCurrent = document.getElementById('replayCurrentBar');
    const elTotal = document.getElementById('replayTotalBars');
    const elTime = document.getElementById('replayBarTime');
    const elPrice = document.getElementById('replayBarPrice');
    const scrubber = document.getElementById('replayScrubber');
    const btnPlay = document.getElementById('btnReplayPlayPause');
    const pnlBadge = document.getElementById('replayPnlBadge');

    if (elCurrent) elCurrent.textContent = currentIdx;
    if (elTotal) elTotal.textContent = totalBars;
    if (scrubber) {
      scrubber.min = Math.min(10, totalBars);
      scrubber.max = totalBars;
      scrubber.value = currentIdx;
    }
    if (currentBar) {
      if (elTime) {
        const d = new Date(currentBar.time * 1000);
        elTime.textContent = `${d.toLocaleDateString('ms-MY', { month:'short', day:'numeric' })} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
      }
      if (elPrice) elPrice.textContent = `$${currentBar.close.toFixed(2)}`;
    }
    if (btnPlay) {
      btnPlay.textContent = fp.replayPlaying ? '⏸ JEDA' : '▶ PLAY';
      btnPlay.style.background = fp.replayPlaying ? '#d97706' : '#4f46e5';
    }
    if (pnlBadge && fp.replayTrades) {
      let totalPnl = 0;
      for (const t of fp.replayTrades) totalPnl += t.pnl;
      totalPnl = Math.round(totalPnl * 100) / 100;
      pnlBadge.textContent = `P&L: ${totalPnl >= 0 ? '+' : ''}$${totalPnl.toFixed(2)}`;
      pnlBadge.style.color = totalPnl >= 0 ? '#34d399' : '#f87171';
      pnlBadge.style.borderColor = totalPnl >= 0 ? '#059669' : '#dc2626';
    }
  }

  sendTrade(action) {
    if (action === 'BUY') {
      const btn = document.getElementById('btnFastBuy');
      if (btn) btn.click();
    } else if (action === 'SELL') {
      const btn = document.getElementById('btnFastSell');
      if (btn) btn.click();
    }
  }

  // --- SaaS Authentication & Customer Admin Panel Logic ---

  _applyUserSignalPermission(allowed) {
    const nextAllowed = (allowed !== false && allowed !== 0);
    const prevAllowed = this.userAllowSignals;
    this.userAllowSignals = nextAllowed;
    window.userAllowSignals = nextAllowed;

    const elTabSig = document.getElementById('tabBtnSignals');
    const elSelSig = document.getElementById('selAppSignalMode');
    const elPaneSig = document.getElementById('tabPaneSignals');
    const elExpDock = document.getElementById('btnExpandDock');
    const elTogDock = document.getElementById('btnToggleDock');
    const elDragH = document.getElementById('dockDragHandle');

    if (!nextAllowed) {
      if (elTabSig) elTabSig.style.display = 'none';
      if (elSelSig) elSelSig.style.display = 'none';
      if (elPaneSig) elPaneSig.style.display = 'none';
      // v136.0: Keep dock expand/toggle/drag controls visible so Signal-OFF users can still open 📰 NEWS tab!
      if (elExpDock) elExpDock.style.display = '';
      if (elTogDock) elTogDock.style.display = '';
      if (elDragH) elDragH.style.display = '';
      if (!this.activeDockTab || this.activeDockTab === 'signals') {
        this.activeDockTab = 'news';
        const elPaneNews = document.getElementById('tabPaneNews');
        if (elPaneNews) elPaneNews.style.display = 'block';
        document.querySelectorAll('.dock-tab[data-tab]').forEach(t => t.classList.toggle('active', t.dataset.tab === 'news'));
        if (!this.isDockCollapsed) this.toggleBottomDock(true);
      }
      this.signalsList = [];
      if (this.bookmap) {
        this.bookmap._bmSignalsHistory = [];
        this.bookmap._persistedBankSvpSignals = [];
      }
      window._activeBookmapBankSvpSignals = [];
      const badge = document.getElementById('badgeSignalWinLoss');
      if (badge) badge.textContent = '0W / 0L';
      if (prevAllowed !== false) {
        this.needsRedraw = true;
        if (this.latestSnapshot) {
          try { if (this.footprint) this.footprint.render(this.latestSnapshot); } catch (e) {}
          try { if (this.bookmap) this.bookmap.render(this.latestSnapshot); } catch (e) {}
        }
      }
    } else {
      if (elTabSig) elTabSig.style.display = '';
      if (elSelSig) elSelSig.style.display = '';
      if (elPaneSig) elPaneSig.style.display = (!this.activeDockTab || this.activeDockTab === 'signals') ? 'block' : 'none';
      if (elExpDock) elExpDock.style.display = '';
      if (elTogDock) elTogDock.style.display = '';
      if (elDragH) elDragH.style.display = '';
      if (prevAllowed === false) {
        this._fetchServerSignals();
        this.needsRedraw = true;
      }
    }
  }

  async initAuthAndAdmin() {
    try {
      const token = localStorage.getItem('session_id');
      const headers = {};
      if (token) headers['X-Session-ID'] = token;
      const res = await fetch('/api/me', { headers });
      if (res.status === 401) {
        window.location.href = '/login?error=unauthorized';
        return;
      }
      const data = await res.json();
      if (data && data.user) {
        const u = data.user;
        this.currentUser = u;
        const allowSig = (String(u.role || '').toLowerCase() === 'admin') || (u.allow_signals === undefined || u.allow_signals === null || Number(u.allow_signals) !== 0);
        this._applyUserSignalPermission(allowSig);
        const elU = document.getElementById('lblUsername');
        const elP = document.getElementById('lblPlanBadge');
        const btnAdmin = document.getElementById('btnOpenAdminModal');

        if (elU) elU.textContent = u.full_name || u.username;
        if (elP) {
          const daysText = u.expires_at === 'never' ? 'SEUMUR HIDUP' : `${u.remaining_days}H`;
          elP.textContent = `${u.plan || 'VIP'} (${daysText})`;
          elP.style.borderColor = u.remaining_days > 5 ? '#38bdf8' : '#f59e0b';
        }
        const btnDock = document.getElementById('btnAdminDock');
        const btnLogout = document.getElementById('btnLogoutDock');
        if (u.role === 'admin') {
          if (btnAdmin) btnAdmin.style.display = 'none'; // Keep top bar clean
          if (btnDock) btnDock.style.display = 'inline-flex'; // Visible beside Rekod Signal
        } else {
          if (btnAdmin) btnAdmin.style.display = 'none';
          if (btnDock) btnDock.style.display = 'none'; // Only admin sees admin panel
        }
        if (btnLogout) {
          btnLogout.style.display = 'inline-flex'; // Always visible beside Rekod Signal
        }

        // Auto open admin modal if URL contains admin=1 or hash #admin
        const urlParams = new URLSearchParams(window.location.search);
        if (urlParams.get('admin') === '1' || window.location.hash === '#admin') {
          if (u.role === 'admin') {
            setTimeout(() => this.openAdminModal(), 250);
          }
        }

        // Single-Device Guard Heartbeat + Live Per-User Signal Permission Sync (every 10s)
        if (!this._singleDeviceGuardTimer) {
          this._singleDeviceGuardTimer = setInterval(async () => {
            if (this._isSessionKicked) return;
            try {
              const curToken = localStorage.getItem('session_id');
              const h = curToken ? { 'X-Session-ID': curToken } : {};
              const checkRes = await fetch('/api/me', { headers: h });
              if (checkRes.status === 401) {
                this._isSessionKicked = true;
                try { localStorage.removeItem('session_id'); } catch (e) {}
                try { if (this.ws) this.ws.close(); } catch (e) {}
                window.location.href = '/login?msg=kicked_other_device';
              } else if (checkRes.ok) {
                const chkData = await checkRes.json();
                if (chkData && chkData.user) {
                  const cu = chkData.user;
                  const canSig = (String(cu.role || '').toLowerCase() === 'admin') || (cu.allow_signals === undefined || cu.allow_signals === null || Number(cu.allow_signals) !== 0);
                  this._applyUserSignalPermission(canSig);
                }
              }
            } catch (err) {}
          }, 10000);
        }
      }
    } catch (e) {
      console.warn('[Auth] Error fetching user profile:', e);
    }
  }

  // ===== v136.0 UNIFIED DOCK TAB SWITCHER (REKOD SIGNAL | ADMIN | NEWS — ZERO BLOCKING POPUPS!) =====
  switchDockTab(tabName, autoExpand = true) {
    let target = String(tabName || 'signals').toLowerCase();
    if (target === 'signals' && this.userAllowSignals === false) {
      target = 'news';
    }
    if (target === 'admin' && (!this.currentUser || this.currentUser.role !== 'admin')) {
      return;
    }

    // Toggle collapse if user clicks the ALREADY-ACTIVE tab while dock is open? Keep intuitive: open if collapsed!
    this.activeDockTab = target;
    document.querySelectorAll('.dock-tab[data-tab]').forEach((t) => {
      t.classList.toggle('active', t.dataset.tab === target);
    });

    const elSig = document.getElementById('tabPaneSignals');
    const elAdmin = document.getElementById('tabPaneAdmin');
    const elNews = document.getElementById('tabPaneNews');
    const elPrec = document.getElementById('tabPanePrecision');
    if (elSig) elSig.style.display = (target === 'signals' && this.userAllowSignals !== false) ? 'block' : 'none';
    if (elAdmin) elAdmin.style.display = target === 'admin' ? 'block' : 'none';
    if (elNews) elNews.style.display = target === 'news' ? 'block' : 'none';
    if (elPrec) elPrec.style.display = target === 'precision' ? 'block' : 'none';

    // Reset dock scroll to top when switching tabs
    const dockContent = document.querySelector('#bottomDock .dock-content');
    if (dockContent) dockContent.scrollTop = 0;

    if (autoExpand && this.isDockCollapsed) {
      this.toggleBottomDock(false);
    }

    if (target === 'signals') {
      this._stopNewsCountdownTicker();
      if (this._renderSignalsJournal) this._renderSignalsJournal(true);
    } else if (target === 'admin') {
      this._stopNewsCountdownTicker();
      this.loadAdminUsers();
    } else if (target === 'precision') {
      this._stopNewsCountdownTicker();
      if (this.latestSnapshot) this._updatePrecisionDashboard(this.latestSnapshot);
    } else if (target === 'news') {
      if (!this._newsFilterTab) this._newsFilterTab = 'UPCOMING';
      if (this._latestMacroNews) {
        this.renderMacroNewsModal(this._latestMacroNews, true);
      }
      this._startNewsCountdownTicker();
      this.fetchMacroNews(false);
    }
  }

  openAdminModal() {
    this.switchDockTab('admin', true);
  }

  closeAdminModal() {
    if (this.activeDockTab === 'admin' && !this.isDockCollapsed) {
      this.toggleBottomDock(true);
    }
  }

  // ===== v136.0 MODUL NEWS XAUUSD (DOCKED TAB — FOREX FACTORY LIVE + SLOT CLUSTER + SNR + 1-KLIK WHAT-IF + AUDIT PIPS) =====
  openNewsModal() {
    this.switchDockTab('news', true);
  }

  closeNewsModal() {
    if (this.activeDockTab === 'news' && !this.isDockCollapsed) {
      this.toggleBottomDock(true);
    }
    this._stopNewsCountdownTicker();
    this.dismissPreNewsAlertPopup();
  }

  // ===== v136.2 PRE-NEWS 5-MINUTE AUTO ALERT POPUP (ACROSS ALL 4 CHARTS: BOOKMAP, CLUSTER, FOOTPRINT, LILIN) =====
  _playPreNewsChime() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const now = ctx.currentTime;
      const playTone = (freq, startOffset, dur) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(freq, now + startOffset);
        gain.gain.setValueAtTime(0.001, now + startOffset);
        gain.gain.exponentialRampToValueAtTime(0.14, now + startOffset + 0.03);
        gain.gain.exponentialRampToValueAtTime(0.001, now + startOffset + dur);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + startOffset);
        osc.stop(now + startOffset + dur + 0.02);
      };
      playTone(880, 0.0, 0.18);
      playTone(1174.66, 0.20, 0.26);
      setTimeout(() => { try { ctx.close(); } catch (e) {} }, 900);
    } catch (e) {}
  }

  _checkPreNewsAutoPopup(mn) {
    if (!mn || typeof mn !== 'object') return;
    const nextEv = mn.next_event;
    if (!nextEv || !nextEv.ts) return;
    const slotTs = Math.floor(Number(nextEv.ts));
    const nowSec = Math.floor(Date.now() / 1000);
    const diffSec = slotTs - nowSec;

    // Trigger window: 5 minutes (300s) BEFORE release through 2 minutes (-120s) AFTER release
    if (diffSec <= 300 && diffSec >= -120) {
      if (this._dismissedNewsSlotTs === slotTs && !this._preNewsPreviewMode) {
        return;
      }
      this._preNewsPreviewMode = false;
      this.showPreNewsAlertPopup(mn, false);
      if (this._alertedNewsSlotTs !== slotTs) {
        this._alertedNewsSlotTs = slotTs;
        this._playPreNewsChime();
      }
    } else if (!this._preNewsPreviewMode) {
      const pop = document.getElementById('preNewsAlertPopup');
      if (pop && pop.style.display !== 'none') {
        pop.style.display = 'none';
      }
    }
  }

  showPreNewsAlertPopup(mn, isPreview = false) {
    const pop = document.getElementById('preNewsAlertPopup');
    if (!pop || !mn) return;
    const esc = (v) => this._escapeHtmlNews(v);
    const nextEv = mn.next_event || (Array.isArray(mn.schedule) && mn.schedule[0]) || null;
    if (!nextEv) return;

    const cluster = mn.next_slot_cluster || null;
    const snr = mn.nearest_snr || {};
    const slotTs = Math.floor(Number(nextEv.ts || 0));
    this._activePreNewsSlotTs = slotTs;
    if (isPreview) {
      this._preNewsPreviewMode = true;
      this._playPreNewsChime();
    }

    const nowSec = Math.floor(Date.now() / 1000);
    const diffSec = slotTs - nowSec;
    const pad = (n) => (n < 10 ? '0' + n : String(n));

    const elBadge = document.getElementById('preNewsPopBadge');
    const elCount = document.getElementById('preNewsPopCountdown');
    const elTitle = document.getElementById('preNewsPopTitle');
    const elMeta = document.getElementById('preNewsPopMeta');
    const elBiasBox = document.getElementById('preNewsPopBiasBox');
    const elBiasBig = document.getElementById('preNewsPopBiasBig');
    const elBiasSub = document.getElementById('preNewsPopBiasSub');
    const elGuide = document.getElementById('preNewsPopGuide');
    const elSnr = document.getElementById('preNewsPopSnr');
    const elWarn = document.getElementById('preNewsPopWarning');

    if (elBadge) {
      elBadge.textContent = isPreview
        ? '🔔 PRATONTON POPUP 5-MINIT PRA-NEWS (AUTO AKTIF 5M SEBELUM BERITA)'
        : (diffSec > 0 ? '🚨 AMARAN HIGH-IMPACT USD — BERSEDIA!' : '🚨 BERITA HIGH-IMPACT USD SEDANG KELUAR!');
    }
    if (elCount) {
      if (diffSec > 0 && diffSec <= 300) {
        const m = Math.floor(diffSec / 60);
        const s = diffSec % 60;
        elCount.textContent = `⏳ ${pad(m)}:${pad(s)}`;
      } else if (diffSec <= 0 && diffSec >= -120) {
        elCount.textContent = `🚨 LIVE (+${Math.abs(diffSec)}s)`;
      } else if (diffSec > 300) {
        const h = Math.floor(diffSec / 3600);
        const m = Math.floor((diffSec % 3600) / 60);
        elCount.textContent = h > 0 ? `${h}j ${pad(m)}m lagi` : `${m}m lagi`;
      } else {
        elCount.textContent = 'SELESAI';
      }
    }

    // Decide directional BUY / SELL verdict (Slot Cluster priority if multi-event, else single event)
    const useCluster = Boolean(cluster && cluster.count >= 2);
    const dir = useCluster ? (cluster.verdict || nextEv.pre_bias || 'BUY') : (nextEv.pre_bias || 'BUY');
    const isBuy = (dir === 'BUY');
    const isSell = (dir === 'SELL');

    if (elTitle) {
      elTitle.textContent = useCluster
        ? `🔥 Slot ${cluster.time_myt} MYT (${cluster.count} Berita USD Serentak)`
        : `🔥 ${nextEv.title}`;
    }
    if (elMeta) {
      if (useCluster) {
        elMeta.textContent = `${cluster.date_myt} • ${cluster.time_myt} MYT | ${(cluster.titles || []).join(' • ')}`;
      } else {
        elMeta.textContent = `${nextEv.date_myt} • ${nextEv.time_myt} MYT | Prev: ${nextEv.previous} | Forecast: ${nextEv.forecast}`;
      }
    }

    const estSlot = (useCluster && cluster.est_pips) ? cluster.est_pips : (nextEv.est_pips || null);
    const estRangeTxt = estSlot ? ` • 🎯 Angg. ${estSlot.range_text}` : '';
    const estPriceTxt = (estSlot && estSlot.price_text) ? ` (${estSlot.price_text} • ATR-1J: ${estSlot.atr_1h_pips}p)` : '';

    if (elBiasBox && elBiasBig) {
      if (isBuy) {
        elBiasBox.style.background = 'linear-gradient(135deg, rgba(16,185,129,0.2), rgba(6,78,59,0.28))';
        elBiasBox.style.borderColor = '#10b981';
        elBiasBig.style.color = '#34d399';
        elBiasBig.textContent = `🟢 BUY XAUUSD${estRangeTxt}`;
        pop.style.borderColor = '#10b981';
      } else if (isSell) {
        elBiasBox.style.background = 'linear-gradient(135deg, rgba(239,68,68,0.2), rgba(127,29,29,0.28))';
        elBiasBox.style.borderColor = '#ef4444';
        elBiasBig.style.color = '#f87171';
        elBiasBig.textContent = `🔴 SELL XAUUSD${estRangeTxt}`;
        pop.style.borderColor = '#ef4444';
      } else {
        elBiasBox.style.background = 'linear-gradient(135deg, rgba(245,158,11,0.18), rgba(120,53,15,0.25))';
        elBiasBox.style.borderColor = '#f59e0b';
        elBiasBig.style.color = '#fde68a';
        elBiasBig.textContent = `⚡ VOLATILITI TINGGI${estRangeTxt}`;
        pop.style.borderColor = '#f59e0b';
      }
    }
    if (elBiasSub) {
      elBiasSub.textContent = useCluster
        ? `Konsensus Slot: ${cluster.verdict_label}${estPriceTxt}`
        : `${nextEv.pre_reason || 'Sahkan dengan angka Actual rasmi.'}${estPriceTxt}`;
    }
    if (elGuide) {
      const bc = nextEv.buy_cond || 'Data Lemah';
      const sc = nextEv.sell_cond || 'Data Kukuh';
      elGuide.innerHTML = `
        <div style="color:#94a3b8; font-size:8.5px; font-weight:800; margin-bottom:2px;">PANDUAN ACTUAL (${esc(nextEv.title.slice(0, 16))}):</div>
        <div style="color:#6ee7b7; font-weight:800;">🟢 BUY &nbsp;: ${esc(bc)}</div>
        <div style="color:#fca5a5; font-weight:800; margin-top:2px;">🔴 SELL : ${esc(sc)}</div>
      `;
    }
    if (elSnr) {
      const r = snr.res;
      const s = snr.sup;
      const rTxt = r ? `<span style="color:#f87171; font-weight:800;">RES $${Number(r.price).toFixed(2)} (+${r.pips}p ${esc(r.tf)})</span>` : 'RES --';
      const sTxt = s ? `<span style="color:#34d399; font-weight:800;">SUP $${Number(s.price).toFixed(2)} (-${s.pips}p ${esc(s.tf)})</span>` : 'SUP --';
      elSnr.innerHTML = `🎯 Zon Sapuan SNR: ${rTxt} &nbsp;|&nbsp; ${sTxt} &nbsp;•&nbsp; <span style="color:#38bdf8;">❄️ Auto News Shield Aktif</span>`;
    }
    if (elWarn) {
      if (useCluster && cluster.whipsaw_risk) {
        elWarn.style.display = 'block';
        elWarn.textContent = cluster.whipsaw_note || '⚠️ Risiko whipsaw tinggi — elak kejar lilin 10–15 saat pertama!';
      } else {
        elWarn.style.display = 'none';
      }
    }

    pop.style.display = 'block';
  }

  dismissPreNewsAlertPopup() {
    const pop = document.getElementById('preNewsAlertPopup');
    if (pop) pop.style.display = 'none';
    if (!this._preNewsPreviewMode && this._activePreNewsSlotTs) {
      this._dismissedNewsSlotTs = this._activePreNewsSlotTs;
    }
    this._preNewsPreviewMode = false;
  }

  _startNewsCountdownTicker() {
    this._stopNewsCountdownTicker();
    this._tickNewsCountdown();
    this._newsCountdownTimer = setInterval(() => this._tickNewsCountdown(), 1000);
  }

  _stopNewsCountdownTicker() {
    if (this._newsCountdownTimer) {
      clearInterval(this._newsCountdownTimer);
      this._newsCountdownTimer = null;
    }
  }

  _tickNewsCountdown() {
    const mn = this._latestMacroNews;
    const el = document.getElementById('newsNextCountdown');
    if (!mn || !el) return;
    const nextEv = mn.next_event;
    if (!nextEv || !nextEv.ts) {
      el.textContent = mn.countdown_text || '--';
      return;
    }
    const nowSec = Math.floor(Date.now() / 1000);
    const diff = Math.floor(Number(nextEv.ts) - nowSec);
    if (diff > 0) {
      const days = Math.floor(diff / 86400);
      const hrs = Math.floor((diff % 86400) / 3600);
      const mins = Math.floor((diff % 3600) / 60);
      const secs = diff % 60;
      const pad = (n) => (n < 10 ? '0' + n : String(n));
      if (days > 0) {
        el.textContent = `${days}h ${hrs}j ${pad(mins)}m ${pad(secs)}s`;
      } else if (hrs > 0) {
        el.textContent = `${hrs}j ${pad(mins)}m ${pad(secs)}s`;
      } else {
        el.textContent = `${mins}m ${pad(secs)}s`;
      }
      if (diff <= 900) {
        el.style.background = 'rgba(239,68,68,0.34)';
        el.style.borderColor = '#ef4444';
        el.style.color = '#fecaca';
      } else if (diff <= 1800) {
        el.style.background = 'rgba(245,158,11,0.28)';
        el.style.borderColor = '#f59e0b';
        el.style.color = '#fde68a';
      } else {
        el.style.background = 'rgba(56,189,248,0.18)';
        el.style.borderColor = '#38bdf8';
        el.style.color = '#bae6fd';
      }
    } else if (diff >= -900) {
      const agoM = Math.floor(Math.abs(diff) / 60);
      const agoS = Math.abs(diff) % 60;
      el.textContent = `🚨 LIVE (+${agoM}m ${agoS < 10 ? '0' + agoS : agoS}s)`;
      el.style.background = 'rgba(239,68,68,0.38)';
      el.style.borderColor = '#ef4444';
      el.style.color = '#fecaca';
    } else {
      el.textContent = mn.countdown_text || 'Selesai';
    }
  }

  _mergeNewsArchive(schedule) {
    const STORAGE_KEY = 'gringgo_news_archive_v1';
    let stored = {};
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') stored = parsed;
      }
    } catch (e) {}

    const keyOf = (ev) => `${Math.round(Number(ev && ev.ts || 0))}_${String(ev && ev.title || '').trim().toLowerCase()}`;
    const byKey = new Map();
    let dirty = false;

    for (const ev of (Array.isArray(schedule) ? schedule : [])) {
      if (!ev || !ev.ts) continue;
      const k = keyOf(ev);
      byKey.set(k, ev);
      if (ev.status === 'DONE' && ev.audit && ev.audit.audited) {
        const prev = stored[k];
        if (!prev || (prev.audit && prev.audit.pips_text) !== ev.audit.pips_text || (prev.audit && prev.audit.verdict) !== ev.audit.verdict) {
          stored[k] = Object.assign({}, ev, { status: 'DONE', countdown_text: 'Selesai', is_today: false, archived: true });
          dirty = true;
        }
      }
    }

    const nowSec = Math.floor(Date.now() / 1000);
    for (const [k, rec] of Object.entries(stored)) {
      if (!byKey.has(k) && rec && Number(rec.ts || 0) > 0 && Number(rec.ts) < nowSec - 1800) {
        byKey.set(k, Object.assign({}, rec, { status: 'DONE', countdown_text: 'Selesai', is_today: false, archived: true }));
      }
    }

    if (dirty) {
      try {
        const entries = Object.entries(stored).sort((a, b) => Number((a[1] && a[1].ts) || 0) - Number((b[1] && b[1].ts) || 0)).slice(-300);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(Object.fromEntries(entries)));
      } catch (e) {}
    }

    return Array.from(byKey.values()).sort((a, b) => Number(a.ts || 0) - Number(b.ts || 0));
  }

  _setNewsFilterTab(tab) {
    this._newsFilterTab = tab;
    if (this._latestMacroNews) {
      this.renderMacroNewsModal(this._latestMacroNews, true);
    }
  }

  _updateNewsFilterTabStyles(upcomingCnt, doneCnt, totalCnt) {
    const activeTab = this._newsFilterTab || 'UPCOMING';
    const tabs = [
      { id: 'btnNewsTabUpcoming', key: 'UPCOMING', label: `⏳ Akan Datang (${upcomingCnt})` },
      { id: 'btnNewsTabDone', key: 'DONE', label: `✅ Selesai (${doneCnt})` },
      { id: 'btnNewsTabAll', key: 'ALL', label: `📋 Semua (${totalCnt})` },
    ];
    tabs.forEach((t) => {
      const btn = document.getElementById(t.id);
      if (!btn) return;
      btn.textContent = t.label;
      if (t.key === activeTab) {
        btn.style.background = 'rgba(56,189,248,0.22)';
        btn.style.borderColor = '#38bdf8';
        btn.style.color = '#bae6fd';
        btn.style.fontWeight = '900';
      } else {
        btn.style.background = 'transparent';
        btn.style.borderColor = 'transparent';
        btn.style.color = '#94a3b8';
        btn.style.fontWeight = '800';
      }
    });
  }

  simulateActualScenario(mode) {
    const sel = document.getElementById('selNewsCalcEvent');
    const inp = document.getElementById('inpNewsActual');
    if (!sel || !inp || !this._latestMacroNews) return;
    const schedule = Array.isArray(this._latestMacroNews.schedule) ? this._latestMacroNews.schedule : [];
    const ev = schedule.find((e) => e.id === sel.value);
    if (!ev) return;

    const baseNum = (ev.forecast_num !== null && ev.forecast_num !== undefined)
      ? Number(ev.forecast_num)
      : (ev.previous_num !== null && ev.previous_num !== undefined ? Number(ev.previous_num) : null);
    if (baseNum === null || !Number.isFinite(baseNum)) return;

    const unit = ev.forecast_unit || '';
    const titleLow = String(ev.title || '').toLowerCase();
    let step = 0.1;
    let decimals = 1;
    if (unit === 'K') {
      step = Math.max(10, Math.round(Math.abs(baseNum) * 0.15));
      decimals = 0;
    } else if (unit === 'M' || unit === 'B') {
      step = 0.2;
      decimals = 1;
    } else if (titleLow.includes('rate')) {
      step = 0.25;
      decimals = 2;
    } else if (unit === '%') {
      step = 0.1;
      decimals = 1;
    } else if (Math.abs(baseNum) >= 20) {
      step = 1.0;
      decimals = 1;
    } else {
      step = 0.2;
      decimals = 1;
    }

    let simVal = baseNum;
    if (mode === 'LOWER') simVal = baseNum - step;
    else if (mode === 'HIGHER') simVal = baseNum + step;

    const fmtVal = decimals > 0 ? simVal.toFixed(decimals) : String(Math.round(simVal));
    inp.value = `${fmtVal}${unit}`;
    this.evaluateActualCalculator();
  }

  async fetchMacroNews(forceRefresh = false) {
    const btn = document.getElementById('btnRefreshNews');
    if (btn) {
      btn.disabled = true;
      btn.textContent = '⏳ Memuat...';
    }
    try {
      const url = forceRefresh ? '/api/news?refresh=1' : '/api/news';
      const curToken = localStorage.getItem('session_id');
      const headers = curToken ? { 'X-Session-ID': curToken } : {};
      const res = await fetch(url, { headers });
      if (res.ok) {
        const raw = await res.json();
        const data = (raw && raw.macro_news && typeof raw.macro_news === 'object') ? raw.macro_news : raw;
        if (data && typeof data === 'object') {
          this._latestMacroNews = data;
          const shieldObj = (raw && raw.news_shield) || data.news_shield || this._latestNewsShield;
          if (shieldObj) this._latestNewsShield = shieldObj;
          this._updateNewsDockBadge(data, shieldObj);
          this.renderMacroNewsModal(data, true);
        }
      }
    } catch (e) {
      console.warn('[NewsModal] Gagal muat turun /api/news:', e);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = '🔄 Muat Semula';
      }
    }
  }

  _updateNewsDockBadge(mn, newsShield) {
    const badge = document.getElementById('badgeNewsDock');
    const btn = document.getElementById('btnNewsDock');
    if (!badge || !mn) return;
    const isFrozen = Boolean((newsShield && newsShield.active) || mn.is_active);
    const isImminent = Boolean(mn.is_imminent);
    if (isFrozen) {
      badge.textContent = '🚨 BEKU';
      badge.style.background = 'rgba(239,68,68,0.35)';
      badge.style.borderColor = '#ef4444';
      badge.style.color = '#fecaca';
      if (btn) btn.style.borderColor = '#ef4444';
    } else if (isImminent && mn.diff_mins > 0) {
      badge.textContent = `${mn.diff_mins}m`;
      badge.style.background = 'rgba(245,158,11,0.3)';
      badge.style.borderColor = '#f59e0b';
      badge.style.color = '#fde68a';
      if (btn) btn.style.borderColor = '#f59e0b';
    } else if (mn.today_count > 0) {
      badge.textContent = `${mn.today_count} HARI INI`;
      badge.style.background = 'rgba(239,68,68,0.22)';
      badge.style.borderColor = 'rgba(248,113,113,0.65)';
      badge.style.color = '#fca5a5';
      if (btn) btn.style.borderColor = 'rgba(56,189,248,0.5)';
    } else {
      const cnt = Number(mn.total_week_high || 0);
      badge.textContent = cnt > 0 ? `${cnt} USD` : 'LIVE';
      badge.style.background = 'rgba(56,189,248,0.18)';
      badge.style.borderColor = 'rgba(56,189,248,0.5)';
      badge.style.color = '#bae6fd';
      if (btn) btn.style.borderColor = 'rgba(56,189,248,0.45)';
    }
  }

  _escapeHtmlNews(str) {
    return String(str ?? '')
      .split('&').join('&amp;')
      .split('<').join('&lt;')
      .split('>').join('&gt;')
      .split('"').join('&quot;');
  }

  renderMacroNewsModal(mn, rebuildTable = true) {
    if (!mn || typeof mn !== 'object') return;
    const esc = (v) => this._escapeHtmlNews(v);
    const shield = mn.news_shield || this._latestNewsShield || null;

    // Header timestamp
    const updEl = document.getElementById('newsLastUpdated');
    if (updEl) {
      updEl.textContent = `${mn.source || 'Forex Factory'} • Kemas kini: ${mn.updated_myt || '--'} • 100% Data Sebenar`;
    }

    // Card 1: Next Slot Cluster + Live Countdown + Nearest Valid SNR
    const nextEv = mn.next_event || null;
    const cluster = mn.next_slot_cluster || null;
    const snr = mn.nearest_snr || {};
    const elNextTitle = document.getElementById('newsNextTitle');
    const elNextMeta = document.getElementById('newsNextMeta');
    const elClusterBadge = document.getElementById('newsClusterBadge');
    const elClusterWarn = document.getElementById('newsClusterWarning');
    const elSnr = document.getElementById('newsNearestSnr');
    const elFreeze = document.getElementById('newsFreezeStatus');

    if (elNextTitle) {
      if (cluster && cluster.count >= 2) {
        elNextTitle.textContent = `🔥 Slot ${cluster.time_myt} (${cluster.count} Berita Serentak)`;
      } else {
        elNextTitle.textContent = nextEv
          ? `${nextEv.tier === 'MEGA' ? '🔥 ' : ''}${nextEv.title}`
          : 'Tiada Berita USD High-Impact Minggu Ini';
      }
    }
    this._tickNewsCountdown();

    if (elClusterBadge) {
      if (cluster && cluster.count >= 2) {
        elClusterBadge.style.display = 'inline-block';
        elClusterBadge.textContent = cluster.verdict_label || `${cluster.count} Acara`;
        if (cluster.verdict === 'BUY') {
          elClusterBadge.style.background = 'rgba(16,185,129,0.18)';
          elClusterBadge.style.borderColor = 'rgba(16,185,129,0.55)';
          elClusterBadge.style.color = '#6ee7b7';
        } else if (cluster.verdict === 'SELL') {
          elClusterBadge.style.background = 'rgba(239,68,68,0.18)';
          elClusterBadge.style.borderColor = 'rgba(239,68,68,0.55)';
          elClusterBadge.style.color = '#fca5a5';
        } else {
          elClusterBadge.style.background = 'rgba(251,191,36,0.16)';
          elClusterBadge.style.borderColor = 'rgba(251,191,36,0.5)';
          elClusterBadge.style.color = '#fde68a';
        }
      } else {
        elClusterBadge.style.display = 'none';
      }
    }
    if (elClusterWarn) {
      if (cluster && cluster.whipsaw_risk) {
        elClusterWarn.style.display = 'block';
        elClusterWarn.textContent = cluster.whipsaw_note || '';
      } else {
        elClusterWarn.style.display = 'none';
      }
    }
    if (elNextMeta) {
      if (cluster && cluster.count >= 2) {
        const previewTitles = (cluster.titles || []).slice(0, 3).join(', ') + ((cluster.titles || []).length > 3 ? '...' : '');
        elNextMeta.textContent = `${cluster.date_myt} • ${cluster.time_myt} MYT | ${previewTitles}`;
      } else {
        elNextMeta.textContent = nextEv
          ? `${nextEv.date_myt} • ${nextEv.time_myt} MYT | Prev: ${nextEv.previous} | Forecast: ${nextEv.forecast}`
          : 'Jadual mingguan Forex Factory sedang dipantau.';
      }
    }
    if (elSnr) {
      const r = snr.res;
      const s = snr.sup;
      if (r || s) {
        const rTxt = r ? `<span style="color:#f87171; font-weight:800;">RES $${Number(r.price).toFixed(2)} (+${r.pips}p ${esc(r.tf)})</span>` : '<span style="color:#64748b;">RES --</span>';
        const sTxt = s ? `<span style="color:#34d399; font-weight:800;">SUP $${Number(s.price).toFixed(2)} (-${s.pips}p ${esc(s.tf)})</span>` : '<span style="color:#64748b;">SUP --</span>';
        elSnr.innerHTML = `🎯 Zon Sapuan SNR: ${rTxt} &nbsp;|&nbsp; ${sTxt}`;
      } else {
        elSnr.textContent = '🎯 Zon Sapuan SNR: Menyelaraskan paras RES / SUP HTF...';
      }
    }
    if (elFreeze) {
      if (shield && shield.active) {
        elFreeze.style.color = '#f87171';
        elFreeze.textContent = `🚨 AUTO NEWS SHIELD AKTIF: ${shield.reason || 'Signal & Auto-Trade Dibekukan'}`;
      } else {
        elFreeze.style.color = '#34d399';
        elFreeze.textContent = '🛡️ Auto News Shield: Aktif (Beku -15m/+15m Mega, -5m/+10m High)';
      }
    }

    // Card 2: Layer 1 Pre-News Consensus Bias + Weekly Accuracy Scorecard
    const elBias = document.getElementById('newsOverallBias');
    const elBiasReason = document.getElementById('newsOverallReason');
    const elBiasCard = document.getElementById('newsBiasCard');
    if (elBias) {
      elBias.textContent = mn.overall_label || '⚪ SEIMBANG';
      if (mn.overall_bias === 'BUY') {
        elBias.style.color = '#34d399';
        if (elBiasCard) elBiasCard.style.borderColor = 'rgba(16,185,129,0.55)';
      } else if (mn.overall_bias === 'SELL') {
        elBias.style.color = '#f87171';
        if (elBiasCard) elBiasCard.style.borderColor = 'rgba(239,68,68,0.55)';
      } else {
        elBias.style.color = '#fde68a';
        if (elBiasCard) elBiasCard.style.borderColor = 'rgba(251,191,36,0.4)';
      }
    }
    if (elBiasReason) elBiasReason.textContent = mn.overall_reason || '';

    // Card 3: Layer 3 Live Orderflow Reaction + Visual DOM Bid/Ask Bar
    const ofr = mn.orderflow_reaction || {};
    const elOfBadge = document.getElementById('newsOrderflowBadge');
    const elOfDesc = document.getElementById('newsOrderflowDesc');
    const elOfCard = document.getElementById('newsOrderflowCard');
    if (elOfBadge) {
      elOfBadge.textContent = ofr.label || '⚪ ORDERFLOW TENANG';
      if (ofr.code === 'BUY') {
        elOfBadge.style.color = '#34d399';
        if (elOfCard) elOfCard.style.borderColor = 'rgba(16,185,129,0.55)';
      } else if (ofr.code === 'SELL') {
        elOfBadge.style.color = '#f87171';
        if (elOfCard) elOfCard.style.borderColor = 'rgba(239,68,68,0.55)';
      } else if (ofr.code === 'WHIPSAW') {
        elOfBadge.style.color = '#fbbf24';
        if (elOfCard) elOfCard.style.borderColor = 'rgba(245,158,11,0.65)';
      } else {
        elOfBadge.style.color = '#bae6fd';
        if (elOfCard) elOfCard.style.borderColor = 'rgba(56,189,248,0.35)';
      }
    }
    if (elOfDesc) elOfDesc.textContent = ofr.desc || '';
    const bidPct = Math.max(5, Math.min(95, Number(ofr.dom_buy_pct ?? 50)));
    const askPct = Number(ofr.dom_sell_pct ?? (100 - bidPct));
    const elDomFill = document.getElementById('newsDomBarFill');
    const elDomBid = document.getElementById('newsDomBidLbl');
    const elDomAsk = document.getElementById('newsDomAskLbl');
    if (elDomFill) elDomFill.style.width = `${bidPct.toFixed(0)}%`;
    if (elDomBid) elDomBid.textContent = `BID ${bidPct.toFixed(0)}%`;
    if (elDomAsk) elDomAsk.textContent = `ASK ${askPct.toFixed(0)}%`;

    // Rules list
    const elRules = document.getElementById('newsRulesList');
    if (elRules && Array.isArray(mn.orderflow_rules) && rebuildTable) {
      elRules.innerHTML = mn.orderflow_rules.map((r) => `<li>${esc(r)}</li>`).join('');
    }

    // v170.0 Permanent Cumulative News Archive (Server + Browser localStorage backup)
    const rawSchedule = Array.isArray(mn.schedule) ? mn.schedule : [];
    const schedule = this._mergeNewsArchive(rawSchedule);

    // Cumulative Accuracy & Pips Scorecard (merged across current week + all archived completed news)
    let acc = mn.accuracy_summary || {};
    if (schedule.length > rawSchedule.length) {
      let cWin = 0, cLoss = 0, maxP = 0, maxT = '';
      const seenTs = {};
      for (const ev of schedule) {
        const aud = ev && ev.audit;
        if (!aud || !aud.audited) continue;
        if (aud.verdict === 'BETUL') cWin++;
        else if (aud.verdict === 'SALAH') cLoss++;
        const pk = Number(aud.peak_pips || 0);
        const tk = String(Math.round(Number(ev.ts || 0)));
        if (!seenTs[tk] || pk > seenTs[tk]) seenTs[tk] = pk;
        if (pk > maxP) { maxP = pk; maxT = ev.title || 'USD News'; }
      }
      const evTot = cWin + cLoss;
      const moves = Object.values(seenTs);
      acc = {
        correct: cWin,
        wrong: cLoss,
        evaluated: evTot,
        audited_events: moves.length,
        win_rate: evTot > 0 ? Math.round((cWin / evTot) * 1000) / 10 : null,
        avg_move_pips: moves.length > 0 ? Math.round(moves.reduce((a, b) => a + b, 0) / moves.length) : 0,
        max_move_pips: maxP,
        max_move_title: maxT,
      };
    }
    const elAccScore = document.getElementById('newsAccScore');
    const elAccAvg = document.getElementById('newsAccAvgPips');
    const elAccMax = document.getElementById('newsAccMaxPips');
    const doneCountAll = schedule.filter((ev) => ev.status !== 'LIVE_WINDOW' && ev.status !== 'UPCOMING').length;
    if (elAccScore) {
      const slotCnt = Number(acc.audited_events || 0);
      if (doneCountAll > 0 || slotCnt > 0) {
        elAccScore.textContent = `${doneCountAll} Acara (${slotCnt} Slot)`;
        elAccScore.style.color = '#38bdf8';
      } else {
        elAccScore.textContent = 'Menanti berita selesai';
        elAccScore.style.color = '#94a3b8';
      }
    }
    // v175.0: Populate live DXY & US10Y Yield inside News Card 2
    const elNewsMacro = document.getElementById('newsMacroYieldsBox');
    const myNews = mn.macro_yields || (this.lastState && this.lastState.macro_yields) || null;
    if (elNewsMacro) {
      if (myNews && myNews.data_ok && (myNews.dxy || myNews.us10y)) {
        const dTxt = myNews.dxy ? `DXY ${Number(myNews.dxy).toFixed(2)} (${myNews.dxy_chg_pct >= 0 ? '+' : ''}${Number(myNews.dxy_chg_pct || 0).toFixed(2)}%)` : '';
        const yTxt = myNews.us10y ? `US10Y ${Number(myNews.us10y).toFixed(2)}% (${myNews.us10y_chg_pct >= 0 ? '+' : ''}${Number(myNews.us10y_chg_pct || 0).toFixed(2)}%)` : '';
        const bTxt = myNews.gold_bias ? ` • ${myNews.gold_bias}` : '';
        elNewsMacro.textContent = `🌐 ${[dTxt, yTxt].filter(Boolean).join(' | ')}${bTxt}`;
        const gb = String(myNews.gold_bias || '');
        elNewsMacro.style.color = (gb.includes('BUY') || gb.includes('BULLISH')) ? '#34d399' : ((gb.includes('SELL') || gb.includes('BEARISH')) ? '#f87171' : '#7dd3fc');
      } else {
        elNewsMacro.textContent = '🌐 DXY / US10Y: Menyambung suapan live...';
        elNewsMacro.style.color = '#94a3b8';
      }
    }
    // v175.0: Auto-collapse Actual Calculator when next news is > 60m away (unless user manually toggled it)
    if (!this._newsCalcUserToggled) {
      const calcBody = document.getElementById('newsCalcBody');
      const btnTog = document.getElementById('btnToggleNewsCalc');
      const diffM = Number(mn.diff_mins != null ? mn.diff_mins : 9999);
      const shouldExpand = Boolean(mn.is_active || (diffM >= -15 && diffM <= 60));
      if (calcBody) calcBody.style.display = shouldExpand ? 'block' : 'none';
      if (btnTog) btnTog.textContent = shouldExpand ? '▾ Lipat' : '▸ Buka Kalkulator';
    }
    // v175.0: Show Engine 7 Blackout Tier + Live Spread in Card 1 Freeze Status
    const elFreezeV175 = document.getElementById('newsFreezeStatus');
    if (elFreezeV175) {
      const spVal = Number(mn.spread_live || (this.lastState && this.lastState.spread) || 0.5).toFixed(2);
      const neTier = (mn.next_event && mn.next_event.tier === 'MEGA') ? '±30m MEGA' : '±15m HIGH';
      elFreezeV175.textContent = mn.is_active
        ? `🚨 ENGINE 7 BLACKOUT AKTIF (${neTier}) • Spread Live: $${spVal}`
        : `🛡️ Engine 7 Blackout: Bersedia (${neTier}) • Spread Live: $${spVal}`;
      elFreezeV175.style.color = mn.is_active ? '#f87171' : '#34d399';
    }
    if (elAccAvg) {
      elAccAvg.textContent = Number(acc.avg_move_pips || 0) > 0 ? `±${acc.avg_move_pips} pips / acara` : 'Belum ada data';
    }
    if (elAccMax) {
      elAccMax.textContent = Number(acc.max_move_pips || 0) > 0
        ? `🏆 Terbesar: ${acc.max_move_pips}p (${acc.max_move_title || 'USD News'})`
        : '🏆 Terbesar: --';
    }

    if (!rebuildTable) return;

    const upcomingList = schedule.filter((ev) => ev.status === 'LIVE_WINDOW' || ev.status === 'UPCOMING');
    const doneList = schedule.filter((ev) => ev.status !== 'LIVE_WINDOW' && ev.status !== 'UPCOMING');

    // Default smart tab: UPCOMING if any upcoming events exist, else ALL
    if (!this._newsFilterTab) {
      this._newsFilterTab = upcomingList.length > 0 ? 'UPCOMING' : 'ALL';
    } else if (this._newsFilterTab === 'UPCOMING' && upcomingList.length === 0 && schedule.length > 0) {
      this._newsFilterTab = 'ALL';
    }
    this._updateNewsFilterTabStyles(upcomingList.length, doneList.length, schedule.length);

    const cntBadge = document.getElementById('newsWeekCountBadge');
    if (cntBadge) {
      cntBadge.textContent = `${schedule.length} USD High (${mn.today_count || 0} Hari Ini • ${doneList.length} Selesai)`;
    }

    // Populate Calculator Selector — prioritize UPCOMING events at the top (plus latest 10 completed)!
    const sel = document.getElementById('selNewsCalcEvent');
    if (sel) {
      const prevVal = sel.value;
      const numericAll = schedule.filter((ev) => ev.rule_type !== 'SPEECH_STATEMENT');
      const numericUp = numericAll.filter((e) => e.status === 'LIVE_WINDOW' || e.status === 'UPCOMING');
      const numericDone = numericAll.filter((e) => e.status !== 'LIVE_WINDOW' && e.status !== 'UPCOMING').slice(-10).reverse();
      const numericSorted = [...numericUp, ...numericDone];
      if (numericSorted.length === 0) {
        sel.innerHTML = '<option value="">Tiada acara berangka (Forecast) minggu ini</option>';
      } else {
        sel.innerHTML = numericSorted.map((ev) => {
          const tag = (ev.status === 'LIVE_WINDOW' || ev.status === 'UPCOMING') ? '⏳ ' : '✅ ';
          const fcTxt = ev.forecast && ev.forecast !== '—' ? `Forecast: ${ev.forecast}` : `Prev: ${ev.previous}`;
          return `<option value="${esc(ev.id)}">${tag}[${esc(ev.date_myt)} ${esc(ev.time_myt)}] ${esc(ev.title)} (${esc(fcTxt)})</option>`;
        }).join('');
        // Keep previous choice ONLY if user explicitly picked it and it's still upcoming (or no upcoming exist)
        const prevObj = numericSorted.find((e) => e.id === prevVal);
        const hasUpcomingNum = numericSorted.some((e) => e.status === 'LIVE_WINDOW' || e.status === 'UPCOMING');
        if (prevObj && (!hasUpcomingNum || prevObj.status === 'LIVE_WINDOW' || prevObj.status === 'UPCOMING')) {
          sel.value = prevVal;
        } else {
          sel.value = numericSorted[0].id;
        }
      }
    }

    // Filter & Smart-Sort rows for table (UPCOMING first when ALL is active!)
    let visibleRows = schedule;
    if (this._newsFilterTab === 'UPCOMING') {
      visibleRows = upcomingList;
    } else if (this._newsFilterTab === 'DONE') {
      visibleRows = [...doneList].reverse();
    } else {
      visibleRows = [...upcomingList, ...[...doneList].reverse()];
    }

    const tbody = document.getElementById('newsTableBody');
    if (!tbody) return;
    if (visibleRows.length === 0) {
      const emptyMsg = this._newsFilterTab === 'UPCOMING'
        ? 'Semua berita USD High-Impact minggu ini telah selesai. Klik tab <b>Selesai</b> untuk melihat audit impak &amp; reaksi.'
        : 'Tiada acara USD High-Impact ditemui dalam suapan Forex Factory minggu ini.';
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; padding:18px; color:#64748b; font-family:var(--font-mono);">${emptyMsg}</td></tr>`;
      return;
    }

    // v180.0 Institutional Macro News Desk (Bloomberg / FinancialJuice style — zero cartoon badges, grouped by date, sticky header)
    let lastDateGrp = '';
    const htmlRows = [];
    for (const ev of visibleRows) {
      const dateLbl = String(ev.date_myt || ev.date_key || 'TARIKH').toUpperCase();
      if (dateLbl !== lastDateGrp) {
        lastDateGrp = dateLbl;
        htmlRows.push(`
          <tr style="background:#0d1526; border-top:1px solid #1e293b; border-bottom:1px solid #1e293b;">
            <td colspan="7" style="padding:3px 10px; font-family:var(--font-mono); font-size:9.2px; font-weight:800; color:#64748b; letter-spacing:0.8px;">
              ${esc(dateLbl)}
            </td>
          </tr>
        `);
      }

      const isLive = ev.status === 'LIVE_WINDOW';
      const isUp = ev.status === 'UPCOMING';
      const isDone = !isLive && !isUp;
      const isMega = ev.tier === 'MEGA';
      const accentBar = isLive ? '#ef4444' : (isMega ? '#f43f5e' : '#f59e0b');
      const rowBg = isLive
        ? 'background:rgba(239,68,68,0.12);'
        : (isUp ? 'background:rgba(14,165,233,0.04);' : 'background:transparent;');
      const canCalc = ev.rule_type !== 'SPEECH_STATEMENT';
      const clickAttr = canCalc
        ? `data-news-id="${esc(ev.id)}" style="cursor:pointer; border-bottom:1px solid rgba(30,41,59,0.75); border-left:3px solid ${accentBar}; ${rowBg}" title="Klik untuk semak / taip Actual di Kalkulator"`
        : `style="border-bottom:1px solid rgba(30,41,59,0.75); border-left:3px solid ${accentBar}; ${rowBg}"`;

      const tierTag = isMega
        ? '<span style="color:#fb7185; font-family:var(--font-mono); font-size:8.8px; font-weight:900; letter-spacing:0.5px; margin-right:5px;">[MEGA]</span>'
        : '<span style="color:#fbbf24; font-family:var(--font-mono); font-size:8.8px; font-weight:800; letter-spacing:0.5px; margin-right:5px;">[HIGH]</span>';

      const prevStr = esc(ev.previous || '—');
      const fcstStr = esc(ev.forecast || '—');
      const actRaw = String(ev.actual || '').trim();
      const hasAct = Boolean(actRaw && actRaw !== '—' && actRaw !== '-');
      const actCell = hasAct
        ? `<span style="color:#f8fafc; font-weight:900;">${esc(actRaw)}</span>`
        : `<span style="color:#475569; font-weight:600;">—</span>`;

      const aud = ev.audit || {};
      const upP = Number(aud.up_pips || 0);
      const dnP = Number(aud.down_pips || 0);
      const netP = Number(aud.net_pips || 0);
      const peakP = Number(aud.peak_pips || Math.max(upP, dnP) || 0);
      const totP = upP + dnP;
      const upBarPct = totP > 0 ? Math.max(6, Math.min(94, Math.round((upP / totP) * 100))) : 50;

      let impactHtml = '';
      let reactionHtml = '';

      if (isDone && aud.audited) {
        const isBullMove = aud.actual_dir === 'BUY';
        const isBearMove = aud.actual_dir === 'SELL';
        const moveCol = isBullMove ? '#10b981' : (isBearMove ? '#f43f5e' : '#f59e0b');
        const arrow = isBullMove ? '▲' : (isBearMove ? '▼' : '↕');
        const signedPeak = isBullMove ? `+${Math.round(peakP)}p` : (isBearMove ? `-${Math.round(peakP)}p` : `±${Math.round(peakP)}p`);
        const signedNet = `${netP >= 0 ? '+' : ''}${Math.round(netP)}p`;
        const miniBar = totP > 0
          ? `<div style="margin-top:3px; width:100%; max-width:160px; height:3px; background:#f43f5e; border-radius:2px; overflow:hidden; display:flex;" title="Naik +${upP}p vs Turun -${dnP}p"><div style="width:${upBarPct}%; height:100%; background:#10b981;"></div></div>`
          : '';
        impactHtml = `
          <div style="display:flex; align-items:baseline; gap:6px; font-family:var(--font-mono); white-space:nowrap;">
            <span style="color:${moveCol}; font-weight:900; font-size:10.5px;">${arrow} ${signedPeak}</span>
            <span style="color:#64748b; font-size:9.3px; font-weight:700;">Net ${signedNet}</span>
          </div>
          ${miniBar}
          <div style="color:#64748b; font-family:var(--font-mono); font-size:8.7px; margin-top:2px; white-space:nowrap;">${esc(aud.price_text || '')}</div>
        `;

        // Institutional reaction classification (eliminates 3x redundant "TURUN" badges!)
        const retainRatio = peakP > 0 ? Math.abs(netP) / peakP : 0;
        let rxLabel = 'SELESAI';
        let rxSub = 'Imbang';
        let rxCol = '#94a3b8';
        if (aud.actual_dir === 'WHIPSAW') {
          rxLabel = '2-HALA / CHOP';
          rxSub = 'Sapuan Dua Arah';
          rxCol = '#f59e0b';
        } else if (peakP >= 40 && retainRatio < 0.40) {
          const retPct = Math.round((1 - retainRatio) * 100);
          rxLabel = 'SWEEP / FADE';
          rxSub = `Retrace ${retPct}%`;
          rxCol = '#38bdf8';
        } else if (isBullMove) {
          rxLabel = 'TREND BULL';
          rxSub = `Kekal ${Math.round(retainRatio * 100)}%`;
          rxCol = '#10b981';
        } else if (isBearMove) {
          rxLabel = 'TREND BEAR';
          rxSub = `Kekal ${Math.round(retainRatio * 100)}%`;
          rxCol = '#f43f5e';
        }
        reactionHtml = `
          <div style="font-family:var(--font-mono); font-size:10px; font-weight:900; color:${rxCol}; letter-spacing:0.4px; white-space:nowrap;">${rxLabel}</div>
          <div style="font-family:var(--font-mono); font-size:8.8px; color:#64748b; margin-top:1px; white-space:nowrap;">${rxSub}</div>
        `;
      } else {
        const est = ev.est_pips || null;
        impactHtml = est
          ? `
            <div style="color:#e2e8f0; font-family:var(--font-mono); font-size:10px; font-weight:800; white-space:nowrap;">${esc(est.short_text)}</div>
            <div style="color:#64748b; font-family:var(--font-mono); font-size:8.7px; margin-top:1px; white-space:nowrap;">${esc(est.price_text || ('ATR-1J: ' + est.atr_1h_pips + 'p'))}</div>
          `
          : `<span style="color:#64748b; font-family:var(--font-mono); font-size:9.8px;">Menanti data</span>`;

        const buyCond = ev.buy_cond || 'Lemah';
        const sellCond = ev.sell_cond || 'Kukuh';
        const cdCol = isLive ? '#ef4444' : '#38bdf8';
        reactionHtml = `
          <div style="font-family:var(--font-mono); font-size:9.8px; font-weight:900; color:${cdCol}; white-space:nowrap;">${isLive ? 'LIVE WINDOW' : esc(ev.countdown_text || 'MENANTI')}</div>
          <div style="font-family:var(--font-mono); font-size:8.8px; color:#94a3b8; margin-top:1px; white-space:nowrap;">
            <span style="color:#10b981;">B:${esc(buyCond)}</span> · <span style="color:#f43f5e;">S:${esc(sellCond)}</span>
          </div>
        `;
      }

      htmlRows.push(`
        <tr ${clickAttr}>
          <td style="padding:5px 8px; font-family:var(--font-mono); font-size:10px; font-weight:800; color:${isLive ? '#f87171' : (isUp ? '#38bdf8' : '#94a3b8')}; white-space:nowrap;">
            ${esc(ev.time_myt || '')}
          </td>
          <td style="padding:5px 8px;">
            <div style="color:${isDone ? '#cbd5e1' : '#f8fafc'}; font-weight:800; font-size:10.8px; line-height:1.25;">${tierTag}${esc(ev.title)}</div>
            <div style="color:#64748b; font-size:9px; margin-top:1px;">${esc(ev.category || '')}</div>
          </td>
          <td style="padding:5px 8px; text-align:right; font-family:var(--font-mono); font-size:10.3px; color:#94a3b8; font-weight:700; white-space:nowrap;">${prevStr}</td>
          <td style="padding:5px 8px; text-align:right; font-family:var(--font-mono); font-size:10.3px; color:#fbbf24; font-weight:800; white-space:nowrap;">${fcstStr}</td>
          <td style="padding:5px 8px; text-align:right; font-family:var(--font-mono); font-size:10.3px; white-space:nowrap;">${actCell}</td>
          <td style="padding:5px 10px;">${impactHtml}</td>
          <td style="padding:5px 10px; text-align:right;">${reactionHtml}</td>
        </tr>
      `);
    }
    tbody.innerHTML = htmlRows.join('');

    // Clicking a numeric row pre-selects it in the Calculator (and expands Calculator if collapsed!)
    tbody.querySelectorAll('tr[data-news-id]').forEach((tr) => {
      tr.addEventListener('click', () => {
        const nid = tr.getAttribute('data-news-id');
        const selEl = document.getElementById('selNewsCalcEvent');
        const inpEl = document.getElementById('inpNewsActual');
        const calcBody = document.getElementById('newsCalcBody');
        const toggleBtn = document.getElementById('btnToggleNewsCalc');
        if (calcBody && calcBody.style.display === 'none') {
          calcBody.style.display = 'block';
          if (toggleBtn) toggleBtn.textContent = '▾ Lipat';
        }
        if (selEl && nid) selEl.value = nid;
        if (inpEl) {
          inpEl.focus();
          inpEl.select();
        }
      });
    });
  }

  _parseMacroNumJS(raw) {
    if (raw === null || raw === undefined) return null;
    let s = String(raw).trim().replace(/,/g, '').replace(/\s+/g, '');
    if (!s || s === '-' || s === '—') return null;
    if (/[%KkMmBbTt]$/.test(s)) s = s.slice(0, -1);
    const n = Number(s);
    return Number.isFinite(n) ? n : null;
  }

  evaluateActualCalculator() {
    const sel = document.getElementById('selNewsCalcEvent');
    const inp = document.getElementById('inpNewsActual');
    const out = document.getElementById('outNewsCalcResult');
    if (!sel || !inp || !out) return;

    const mn = this._latestMacroNews;
    const schedule = (mn && Array.isArray(mn.schedule)) ? mn.schedule : [];
    const ev = schedule.find((e) => e.id === sel.value);
    if (!ev) {
      out.innerHTML = '<span style="color:#fbbf24;">⚠️ Sila pilih acara berita USD High-Impact terlebih dahulu.</span>';
      return;
    }

    const actualRaw = inp.value.trim();
    const actualNum = this._parseMacroNumJS(actualRaw);
    if (actualNum === null) {
      out.innerHTML = '<span style="color:#f87171;">⚠️ Format angka Actual tidak sah. Contoh sah: <b>0.2%</b>, <b>185K</b>, <b>4.25%</b>, atau <b>51.4</b>.</span>';
      return;
    }

    const refLabel = (ev.forecast_num !== null && ev.forecast_num !== undefined) ? 'Forecast' : 'Previous';
    const refNum = (ev.forecast_num !== null && ev.forecast_num !== undefined) ? Number(ev.forecast_num) : (ev.previous_num !== null && ev.previous_num !== undefined ? Number(ev.previous_num) : null);
    const refStr = refLabel === 'Forecast' ? ev.forecast : ev.previous;

    if (refNum === null || !Number.isFinite(refNum)) {
      out.innerHTML = '<span style="color:#fbbf24;">⚠️ Acara ini tidak mempunyai angka rujukan Forecast/Previous untuk dikira. Rujuk Reaksi Orderflow Live.</span>';
      return;
    }

    const diff = Number((actualNum - refNum).toFixed(4));
    const absDiff = Math.abs(diff);
    const relPct = refNum !== 0 ? (absDiff / Math.abs(refNum)) * 100 : (absDiff * 100);
    const isStrong = relPct >= 10.0 || absDiff >= 0.2;

    // PRO_USD: Actual < Ref -> BUY XAUUSD; Actual > Ref -> SELL XAUUSD
    // INVERSE_UNEMP: Actual > Ref -> BUY XAUUSD; Actual < Ref -> SELL XAUUSD
    let dir = 'NEUTRAL';
    if (diff !== 0) {
      if (ev.rule_type === 'INVERSE_UNEMP') {
        dir = diff > 0 ? 'BUY' : 'SELL';
      } else {
        dir = diff < 0 ? 'BUY' : 'SELL';
      }
    }

    const ofr = (mn && mn.orderflow_reaction) ? mn.orderflow_reaction : {};
    let alignHtml = '';
    if (dir !== 'NEUTRAL' && ofr.code) {
      if (ofr.code === dir) {
        alignHtml = `<div style="margin-top:5px; color:#34d399; font-weight:800;">✅ PENGESAHAN ORDERFLOW SEJAJAR: Reaksi Live (${this._escapeHtmlNews(ofr.label)}) mengesahkan arah ${dir}!</div>`;
      } else if (ofr.code === 'WHIPSAW') {
        alignHtml = `<div style="margin-top:5px; color:#fbbf24; font-weight:800;">⚠️ AMARAN WHIPSAW: Orderflow 10m menunjukkan sapuan SL 2-hala — tunggu stabil sebelum entry ${dir}!</div>`;
      } else if (ofr.code !== 'NEUTRAL') {
        alignHtml = `<div style="margin-top:5px; color:#fbbf24; font-weight:800;">⚠️ PERHATIAN DIVERGENCE: Orderflow Live (${this._escapeHtmlNews(ofr.label)}) belum sejajar dengan angka Actual — tunggu retest & pengesahan Footprint!</div>`;
      }
    }

    const unit = ev.forecast_unit || '';
    const diffSigned = `${diff > 0 ? '+' : ''}${diff}${unit}`;

    // v136.3 Volatility-anchored pips projection scaled by surprise size (Normal vs Kejutan Besar)
    const estObj = ev.est_pips || {};
    const baseMin = Number(estObj.min_pips || 140);
    const baseMax = Number(estObj.max_pips || 280);
    const midP = Math.round(((baseMin + baseMax) / 2) / 5) * 5;
    const projLo = isStrong ? midP : baseMin;
    const projHi = isStrong ? Math.round((baseMax * 1.2) / 5) * 5 : midP;
    const curSpot = Number((mn && mn.orderflow_reaction && mn.orderflow_reaction.last_price) || 0);

    if (dir === 'BUY') {
      const tag = isStrong ? '🟢 STRONG BUY XAUUSD' : '🟢 BUY XAUUSD';
      const tgtTxt = curSpot > 100 ? ` (Sasaran ~$${(curSpot + projLo / 10).toFixed(2)} – $${(curSpot + projHi / 10).toFixed(2)})` : '';
      out.style.borderColor = '#10b981';
      out.style.background = 'rgba(16,185,129,0.14)';
      out.innerHTML = `
        <div style="color:#34d399; font-weight:900; font-size:13px;">${tag} — 🎯 Angg. +${projLo} – ${projHi} pips${tgtTxt}</div>
        <div style="color:#e2e8f0; margin-top:3px;"><b>${this._escapeHtmlNews(ev.title)}</b>: Actual <b>${this._escapeHtmlNews(actualRaw)}</b> vs ${refLabel} <b>${this._escapeHtmlNews(refStr)}</b> (Sisihan: <b>${this._escapeHtmlNews(diffSigned)}</b>) → Data USD lemah menekan DXY & menyokong lonjakan Emas.</div>
        ${alignHtml}
      `;
    } else if (dir === 'SELL') {
      const tag = isStrong ? '🔴 STRONG SELL XAUUSD' : '🔴 SELL XAUUSD';
      const tgtTxt = curSpot > 100 ? ` (Sasaran ~$${(curSpot - projLo / 10).toFixed(2)} – $${(curSpot - projHi / 10).toFixed(2)})` : '';
      out.style.borderColor = '#ef4444';
      out.style.background = 'rgba(239,68,68,0.14)';
      out.innerHTML = `
        <div style="color:#f87171; font-weight:900; font-size:13px;">${tag} — 🎯 Angg. -${projLo} – ${projHi} pips${tgtTxt}</div>
        <div style="color:#e2e8f0; margin-top:3px;"><b>${this._escapeHtmlNews(ev.title)}</b>: Actual <b>${this._escapeHtmlNews(actualRaw)}</b> vs ${refLabel} <b>${this._escapeHtmlNews(refStr)}</b> (Sisihan: <b>${this._escapeHtmlNews(diffSigned)}</b>) → Data USD kukuh menguatkan DXY & menekan harga Emas.</div>
        ${alignHtml}
      `;
    } else {
      out.style.borderColor = '#fbbf24';
      out.style.background = 'rgba(251,191,36,0.10)';
      out.innerHTML = `
        <div style="color:#fde68a; font-weight:900; font-size:13px;">⚪ SEIMBANG (TIADA KEJUTAN) — ${this._escapeHtmlNews(ev.title)}</div>
        <div style="color:#e2e8f0; margin-top:3px;">Actual <b>${this._escapeHtmlNews(actualRaw)}</b> tepat sama dengan ${refLabel} <b>${this._escapeHtmlNews(refStr)}</b>. Tiada kelebihan fundamental — ikut struktur SNR & Reaksi Orderflow Live sahaja.</div>
      `;
    }
  }

  async logout() {
    try {
      localStorage.removeItem('session_id');
      await fetch('/api/logout', { method: 'POST' });
    } catch (e) {}
    window.location.href = '/login';
  }

  async loadAdminUsers() {
    const tbody = document.getElementById('usersTableBody');
    if (!tbody) return;
    tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:18px; color:#94a3b8;">Memuatkan senarai pengguna...</td></tr>';

    try {
      const res = await fetch('/api/admin/users');
      if (!res.ok) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:18px; color:#ef4444;">Gagal memuatkan senarai pengguna. Sila log masuk semula sebagai Admin.</td></tr>';
        return;
      }
      const data = await res.json();
      const users = data.users || [];

      // Update stat cards
      let total = users.length;
      let active = 0;
      let expired = 0;
      let lifetime = 0;

      users.forEach(u => {
        if (u.expires_at === 'never') lifetime++;
        if (u.status_label === 'AKTIF') active++;
        else if (u.status_label === 'TAMAT TEMPOH') expired++;
      });

      const elTotal = document.getElementById('statTotalUsers');
      const elActive = document.getElementById('statActiveUsers');
      const elExpired = document.getElementById('statExpiredUsers');
      const elLifetime = document.getElementById('statLifetimeUsers');

      if (elTotal) elTotal.textContent = total;
      if (elActive) elActive.textContent = active;
      if (elExpired) elExpired.textContent = expired;
      if (elLifetime) elLifetime.textContent = lifetime;

      if (users.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:18px; color:#94a3b8;">Tiada pengguna ditemui.</td></tr>';
        return;
      }

      tbody.innerHTML = '';
      users.forEach(u => {
        const tr = document.createElement('tr');
        tr.style.borderBottom = '1px solid #1e293b';

        const daysStr = u.expires_at === 'never' ? '<span style="color:#fbbf24; font-weight:700;">∞ Seumur Hidup</span>' : (u.remaining_days > 0 ? `<b style="color:#38bdf8;">${u.remaining_days} Hari</b>` : '<b style="color:#ef4444;">Tamat</b>');

        const sigOn = (u.role === 'admin') || (u.allow_signals === undefined || u.allow_signals === null || Number(u.allow_signals) !== 0);
        const loginCnt = Number(u.login_count || 0);
        const lastLoginStr = u.last_login_myt || '';
        const lastSeenStr = u.last_seen_myt || '';
        const loginActivityHtml = loginCnt > 0
          ? `<div style="line-height:1.3;">
               <span style="display:inline-block; padding:1px 5px; border-radius:3px; font-size:9px; font-weight:800; background:rgba(56,189,248,0.14); border:1px solid rgba(56,189,248,0.4); color:#38bdf8;">${loginCnt}x Login</span>
               <div style="font-size:9px; color:#cbd5e1; margin-top:2px;">Masuk: ${lastLoginStr || '--'}</div>
               ${lastSeenStr && lastSeenStr !== lastLoginStr ? `<div style="font-size:8.5px; color:#34d399;">Aktif: ${lastSeenStr}</div>` : ''}
             </div>`
          : `<span style="font-size:9.5px; color:#64748b;">Belum pernah</span>`;
        tr.innerHTML = `
          <td style="padding:8px 8px; color:#fff; font-weight:700;">
            ${u.role === 'admin' ? '👑 ' : '👤 '}${u.username}
          </td>
          <td style="padding:8px 8px; color:#cbd5e1;">
            ${u.full_name} ${u.notes ? `<span style="color:#64748b; font-size:9.5px;">(${u.notes})</span>` : ''}
          </td>
          <td style="padding:8px 8px; color:#a5b4fc;">
            ${u.plan}
          </td>
          <td style="padding:8px 8px;">
            ${daysStr}
          </td>
          <td style="padding:8px 8px;">
            <span style="display:inline-block; padding:1px 6px; border-radius:3px; font-size:9px; font-weight:800; background:rgba(0,0,0,0.4); border:1px solid ${u.status_color}; color:${u.status_color};">
              ${u.status_label}
            </span>
          </td>
          <td style="padding:8px 8px;">
            ${loginActivityHtml}
          </td>
          <td style="padding:8px 8px; text-align:center;">
            ${u.role !== 'admin' ? `
              <button class="btn-user-action" data-action="toggle_sig" data-id="${u.id}" data-sig="${sigOn ? 1 : 0}" style="background:${sigOn ? '#059669' : '#991b1b'}; border:1px solid ${sigOn ? '#34d399' : '#f87171'}; color:#fff; border-radius:4px; padding:2px 7px; font-size:9px; cursor:pointer; font-weight:800;" title="Klik untuk ON / OFF Signal & Rekod Signal bagi pengguna ini">${sigOn ? '📡 ON' : '🔇 OFF'}</button>
            ` : '<span style="font-size:9px; color:#34d399; font-weight:800;">📡 SENTIASA ON</span>'}
          </td>
          <td style="padding:8px 8px; text-align:right;">
            <div style="display:inline-flex; gap:3px; justify-content:flex-end;">
              ${u.role !== 'admin' ? `
                <button class="btn-user-action" data-action="renew" data-id="${u.id}" style="background:#0284c7; color:#fff; border:none; border-radius:3px; padding:2px 6px; font-size:9.5px; cursor:pointer; font-weight:700;" title="Tambah 30 Hari Langganan">+30H</button>
                <button class="btn-user-action" data-action="toggle" data-id="${u.id}" data-active="${u.is_active}" style="background:${u.is_active ? '#e11d48' : '#059669'}; color:#fff; border:none; border-radius:3px; padding:2px 6px; font-size:9.5px; cursor:pointer; font-weight:700;">${u.is_active ? 'Gantung' : 'Aktifkan'}</button>
                <button class="btn-user-action" data-action="delete" data-id="${u.id}" data-username="${u.username}" style="background:#475569; color:#fca5a5; border:none; border-radius:3px; padding:2px 6px; font-size:9.5px; cursor:pointer; font-weight:700;" title="Padam Akaun">🗑️</button>
              ` : '<span style="font-size:9.5px; color:#fbbf24; font-weight:700;">Pentadbir Sistem</span>'}
            </div>
          </td>
        `;
        tbody.appendChild(tr);
      });

      // Bind action buttons
      tbody.querySelectorAll('.btn-user-action').forEach(btn => {
        btn.addEventListener('click', async (e) => {
          const action = btn.dataset.action;
          const id = btn.dataset.id;
          if (action === 'renew') {
            await this.updateUser(id, { add_days: 30 });
          } else if (action === 'toggle_sig') {
            const curSig = parseInt(btn.dataset.sig) === 1;
            await this.updateUser(id, { allow_signals: curSig ? 0 : 1 });
          } else if (action === 'toggle') {
            const currentActive = parseInt(btn.dataset.active) === 1;
            await this.updateUser(id, { is_active: currentActive ? 0 : 1 });
          } else if (action === 'delete') {
            const uname = btn.dataset.username;
            if (confirm(`Adakah anda pasti ingin memadamkan pengguna '${uname}'?`)) {
              await this.deleteUser(id);
            }
          }
        });
      });

    } catch (e) {
      console.error('[Admin] Error loading users:', e);
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:18px; color:#ef4444;">Ralat memuatkan data.</td></tr>';
    }
  }

  async updateUser(userId, data) {
    try {
      const res = await fetch(`/api/admin/users/${userId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      });
      const resData = await res.json();
      if (res.ok) {
        this.showToast(`✅ ${resData.message}`);
        this.loadAdminUsers();
      } else {
        this.showToast(`❌ ${resData.detail || resData.message}`);
      }
    } catch (e) {
      this.showToast(`❌ Ralat kemas kini: ${e.message}`);
    }
  }

  async deleteUser(userId) {
    try {
      const res = await fetch(`/api/admin/users/${userId}`, { method: 'DELETE' });
      const resData = await res.json();
      if (res.ok) {
        this.showToast(`✅ ${resData.message}`);
        this.loadAdminUsers();
      } else {
        this.showToast(`❌ ${resData.detail || resData.message}`);
      }
    } catch (e) {
      this.showToast(`❌ Ralat padam: ${e.message}`);
    }
  }

  async handleCreateUser(e) {
    e.preventDefault();
    const username = document.getElementById('newUsername').value.trim();
    const password = document.getElementById('newPassword').value.trim();
    const fullName = document.getElementById('newFullName').value.trim();
    const planVal = document.getElementById('newPlanDuration').value;
    const allowSigEl = document.getElementById('newAllowSignals');
    const allowSignals = allowSigEl ? (allowSigEl.value === '0' ? 0 : 1) : 1;
    const [daysStr, planTitle] = planVal.split('|');
    const durationDays = parseInt(daysStr);

    const btnSubmit = document.getElementById('btnSubmitCreateUser');
    btnSubmit.disabled = true;
    btnSubmit.textContent = 'Menjana ID...';

    try {
      const res = await fetch('/api/admin/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username,
          password,
          full_name: fullName,
          role: 'member',
          plan: planTitle,
          duration_days: durationDays,
          notes: fullName,
          allow_signals: allowSignals
        })
      });

      const data = await res.json();
      if (res.ok) {
        this.showToast(`✅ ID Pembeli '${username}' berjaya diaktifkan!`);

        // Generate ready-to-send WhatsApp receipt
        const receiptBox = document.getElementById('receiptBox');
        const receiptText = document.getElementById('receiptText');
        const daysLabel = durationDays === -1 ? 'SEUMUR HIDUP (VIP LIFETIME)' : `${durationDays} HARI`;

        const waMessage = `Salam ${fullName}!
Tahniah, akses Terminal XAUUSD.FLOW PRO anda telah diaktifkan secara rasmi:

🔗 Laman Web: https://gringgo-orderflow.onrender.com
👤 ID Pengguna: ${username}
🔑 Kata Laluan: ${password}
📅 Pakej Akses: ${planTitle} (${daysLabel})

Selamat berdagang dan semoga beroleh profit konsisten!`;

        if (receiptBox && receiptText) {
          receiptText.value = waMessage;
          receiptBox.style.display = 'block';
        }

        // Reset form inputs except receipt
        document.getElementById('newUsername').value = '';
        document.getElementById('newPassword').value = '';
        document.getElementById('newFullName').value = '';

        this.loadAdminUsers();
      } else {
        this.showToast(`❌ ${data.detail || data.message}`);
      }
    } catch (err) {
      this.showToast(`❌ Ralat pelayan: ${err.message}`);
    } finally {
      btnSubmit.disabled = false;
      btnSubmit.textContent = '➕ Cipta ID & Aktifkan';
    }
  }

  // ==================== V14.0 PRO ENHANCEMENT METHODS ====================

  _initAudioEngine() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        this._audioCtx = new AudioCtx();
      }
    } catch (e) {
      console.warn('[AudioEngine] Web Audio not supported', e);
    }
  }

  playInstitutionalChime(type) {
    if (!this.audioEnabled) return;
    try {
      if (!this._audioCtx) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) this._audioCtx = new AudioCtx();
      }
      if (this._audioCtx && this._audioCtx.state === 'suspended') {
        this._audioCtx.resume();
      }
      if (!this._audioCtx) return;

      const ctx = this._audioCtx;
      const now = ctx.currentTime;

      if (type === 'BUY') {
        const osc1 = ctx.createOscillator();
        const osc2 = ctx.createOscillator();
        const gain = ctx.createGain();

        osc1.type = 'triangle';
        osc2.type = 'sine';

        osc1.frequency.setValueAtTime(523.25, now);
        osc1.frequency.exponentialRampToValueAtTime(783.99, now + 0.14);

        osc2.frequency.setValueAtTime(659.25, now);
        osc2.frequency.exponentialRampToValueAtTime(1046.50, now + 0.14);

        gain.gain.setValueAtTime(0.18, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.35);

        osc1.connect(gain);
        osc2.connect(gain);
        gain.connect(ctx.destination);

        osc1.start(now);
        osc2.start(now);
        osc1.stop(now + 0.35);
        osc2.stop(now + 0.35);

      } else if (type === 'SELL') {
        const osc1 = ctx.createOscillator();
        const osc2 = ctx.createOscillator();
        const gain = ctx.createGain();

        osc1.type = 'sawtooth';
        osc2.type = 'sine';

        osc1.frequency.setValueAtTime(783.99, now);
        osc1.frequency.exponentialRampToValueAtTime(440.00, now + 0.16);

        osc2.frequency.setValueAtTime(659.25, now);
        osc2.frequency.exponentialRampToValueAtTime(329.63, now + 0.16);

        gain.gain.setValueAtTime(0.15, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.38);

        osc1.connect(gain);
        osc2.connect(gain);
        gain.connect(ctx.destination);

        osc1.start(now);
        osc2.start(now);
        osc1.stop(now + 0.38);
        osc2.stop(now + 0.38);

      } else if (type === 'ICEBERG') {
        // High harmonic crystal shimmer for institutional iceberg absorption
        const osc1 = ctx.createOscillator();
        const osc2 = ctx.createOscillator();
        const gain = ctx.createGain();
        osc1.type = 'sine';
        osc2.type = 'triangle';
        osc1.frequency.setValueAtTime(1046.50, now); // C6
        osc1.frequency.exponentialRampToValueAtTime(1318.51, now + 0.15); // E6
        osc2.frequency.setValueAtTime(1567.98, now); // G6
        osc2.frequency.exponentialRampToValueAtTime(2093.00, now + 0.15); // C7
        gain.gain.setValueAtTime(0.20, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.40);
        osc1.connect(gain);
        osc2.connect(gain);
        gain.connect(ctx.destination);
        osc1.start(now);
        osc2.start(now);
        osc1.stop(now + 0.40);
        osc2.stop(now + 0.40);

      } else if (type === 'WHALE') {
        // Deep sub-bass pulse (sonar thud) for heavy institutional sweep
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(130, now);
        osc.frequency.exponentialRampToValueAtTime(45, now + 0.45);
        gain.gain.setValueAtTime(0.35, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.50);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.50);

      } else if (type === 'SWEEP') {
        // Two-tone alerting chime for Session & Liquidity Sweeps
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sawtooth';
        osc.frequency.setValueAtTime(880, now);
        osc.frequency.setValueAtTime(1174.66, now + 0.12);
        gain.gain.setValueAtTime(0.20, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.38);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.38);

      } else {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(880, now);
        osc.frequency.setValueAtTime(1174.66, now + 0.08);
        gain.gain.setValueAtTime(0.20, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.22);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.22);
      }
    } catch (e) {
      console.warn('[AudioEngine Error]', e);
    }
  }

  _setupDomToggle() {
    const workspace = document.querySelector('.main-workspace');
    const toggleButtons = [
      document.getElementById('btnToggleDOM'),
      document.getElementById('btnToggleDOMTop'),
      document.getElementById('mobileDomFab')
    ].filter(Boolean);

    const toggleDOM = () => {
      if (!workspace) return;
      const isMobile = window.innerWidth <= 900;
      
      if (isMobile) {
        const isForcedOpen = workspace.classList.toggle('dom-forced-open');
        workspace.classList.toggle('dom-collapsed', !isForcedOpen);
        const fabTxt = document.getElementById('mobileDomFabText');
        if (fabTxt) fabTxt.textContent = isForcedOpen ? '✕ CARTA' : '📊 DOM';
        this.showToast(isForcedOpen ? '📊 Tangga DOM Dibuka' : '📈 Mod Skrin Penuh Carta Aktif');
      } else {
        const isCollapsed = workspace.classList.toggle('dom-collapsed');
        toggleButtons.forEach(btn => {
          if (btn.id !== 'mobileDomFab') {
            btn.classList.toggle('active', !isCollapsed);
            btn.style.opacity = isCollapsed ? '0.6' : '1.0';
          }
        });
        if (!isCollapsed) {
          const savedW = localStorage.getItem('gringgo_dom_width') || '255';
          workspace.style.gridTemplateColumns = `1fr ${parseInt(savedW, 10)}px`;
        } else {
          workspace.style.gridTemplateColumns = '1fr 0px';
        }
        window.dispatchEvent(new Event('resize'));
        this.showToast(isCollapsed ? '📈 Mod Skrin Penuh: Carta 100% Lebar' : '📊 Tangga DOM Dibuka');
      }

      setTimeout(() => {
        window.dispatchEvent(new Event('resize'));
        if (this.latestSnapshot) {
          if (this.bookmap && this.currentView === 'bookmap') this.bookmap.render(this.latestSnapshot || this.bookmap._latestSnapshot);
          if (this.footprint && this.currentView !== 'bookmap') this.footprint.render(this.latestSnapshot);
        }
      }, 50);
    };

    toggleButtons.forEach(btn => btn.addEventListener('click', toggleDOM));

    const btnToggleSound = document.getElementById('btnToggleSound');
    if (btnToggleSound) {
      btnToggleSound.addEventListener('click', () => {
        this.audioEnabled = !this.audioEnabled;
        btnToggleSound.classList.toggle('active', this.audioEnabled);
        btnToggleSound.textContent = this.audioEnabled ? '🔊' : '🔇';
        this.showToast(this.audioEnabled ? '🔊 Audio Isyarat Institusi: AKTIF' : '🔇 Audio: BISU');
        if (this.audioEnabled) this.playInstitutionalChime('BUY');
      });
    }
  }

  _setupMobileTouchGestures() {
    const targets = [
      { canvas: this.bookmapCanvas, getMod: () => this.bookmap, type: 'bookmap' },
      { canvas: this.footprintCanvas, getMod: () => this.footprint, type: 'footprint' }
    ].filter(item => Boolean(item.canvas));

    targets.forEach(({ canvas, getMod, type }) => {
      let isTouching = false;
      let isPinching = false;
      let touchStartX = 0;
      let touchStartY = 0;
      let startPriceOffset = 0;
      let startTimeOffset = 0;
      let startBarOffset = 0;
      let startSpan = 4.5;
      let startZoom = 1.0;
      let startCandleW = 10;
      let startCols = 12;
      let startFpBars = 10;
      let startCsBars = 35;
      let initialPinchDist = 0;
      let didPinchZoom = false;
      let lastTapTime = 0;
      let twoFingerStartX = 0;
      let twoFingerStartY = 0;
      let twoFingerCurX = 0;
      let twoFingerCurY = 0;

      const getPinchDistance = (t1, t2) => {
        const dx = t1.clientX - t2.clientX;
        const dy = t1.clientY - t2.clientY;
        return Math.hypot(dx, dy);
      };

      // 1. TOUCH START: Check On-Canvas Buttons FIRST, then initiate chart pan / pinch / double-tap
      canvas.addEventListener('touchstart', (e) => {
        if (e.cancelable) e.preventDefault();
        e.stopPropagation();

        // Auto-close Layers dropdown or mobile DOM drawer when user taps on the chart canvas
        const layersMenu = document.getElementById('layersDropdownMenu');
        if (layersMenu && layersMenu.style.display !== 'none') {
          layersMenu.style.display = 'none';
        }
        const wsEl = document.querySelector('.main-workspace');
        if (wsEl && wsEl.classList.contains('dom-forced-open') && window.innerWidth <= 900) {
          wsEl.classList.remove('dom-forced-open');
          wsEl.classList.add('dom-collapsed');
          const domTab = document.getElementById('mobTabDom');
          if (domTab) domTab.classList.remove('active-dom');
        }

        const mod = getMod();
        const rect = canvas.getBoundingClientRect();

        if (e.touches.length === 1) {
          const t = e.touches[0];
          touchStartX = t.clientX - rect.left;
          touchStartY = t.clientY - rect.top;

          if (mod) {
            // A. Check Floating Mobile Quick Capsule (🎯 PUSAT | ➕ | ➖) Hitboxes FIRST!
            if (mod.mobileHitboxes && mod.mobileHitboxes.length > 0) {
              for (const hb of mod.mobileHitboxes) {
                if (touchStartX >= hb.x - 4 && touchStartX <= hb.x + hb.w + 4 && touchStartY >= hb.y - 4 && touchStartY <= hb.y + hb.h + 4) {
                  hb.action();
                  if (navigator.vibrate) { try { navigator.vibrate(20); } catch (err) {} }
                  if (this.latestSnapshot) { try { mod.render(this.latestSnapshot); } catch (err) {} }
                  isTouching = false;
                  return;
                }
              }
            }
            // B. Check Cluster / Candlestick Top HUD Pills Hitboxes
            if (mod.cdToolbarHitboxes && mod.cdToolbarHitboxes.length > 0) {
              for (const hb of mod.cdToolbarHitboxes) {
                if (touchStartX >= hb.x && touchStartX <= hb.x + hb.w && touchStartY >= hb.y && touchStartY <= hb.y + hb.h) {
                  if (hb.onClick) hb.onClick();
                  if (navigator.vibrate) { try { navigator.vibrate(18); } catch (err) {} }
                  if (this.latestSnapshot) { try { mod.render(this.latestSnapshot); } catch (err) {} }
                  isTouching = false;
                  return;
                }
              }
            }
            // C. Check Bookmap Top HUD Pills Hitboxes
            if (mod.bmHudHitboxes && mod.bmHudHitboxes.length > 0) {
              for (const hb of mod.bmHudHitboxes) {
                if (touchStartX >= hb.x && touchStartX <= hb.x + hb.w && touchStartY >= hb.y && touchStartY <= hb.y + hb.h) {
                  if (hb.onClick) hb.onClick();
                  if (navigator.vibrate) { try { navigator.vibrate(18); } catch (err) {} }
                  if (this.latestSnapshot) { try { mod.render(this.latestSnapshot); } catch (err) {} }
                  isTouching = false;
                  return;
                }
              }
            }
          }

          isTouching = true;
          isPinching = false;

          if (mod) {
            startPriceOffset = mod.priceOffset || 0;
            if (type === 'bookmap') {
              startTimeOffset = mod.timeOffsetMs || 0;
              startSpan = mod.bmHalfSpan || 4.5;
              mod._isDragging = true;
              mod._dragStartX = touchStartX;
              mod._dragStartY = touchStartY;
              mod._dragStartOffset = startPriceOffset;
              mod._dragStartTimeOffset = startTimeOffset;
              mod._dragStartSpan = startSpan;
              mod._dragMode = (touchStartX < (mod.CHART_LEFT || 0) || touchStartX > (mod.CHART_RIGHT || canvas.width)) ? 'scale' : 'pan';
            } else {
              startBarOffset = mod.barOffset || 0;
              startZoom = mod.viewMode === 'candlestick' ? (mod.csVerticalScale || 1.0) : (mod.fpUserVerticalZoom || mod.verticalZoom || 1.0);
              startCols = mod.cdVisibleCols || 12;
              mod._isDragging = true;
              mod._dragStartX = touchStartX;
              mod._dragStartY = touchStartY;
              mod._dragStartOffset = startPriceOffset;
              mod._dragStartBarOffset = startBarOffset;
              mod._dragStartZoom = startZoom;

              // Komponen 10: Touch Navigation Toolbar Panel & Draggable Blue Slider
              const navStripH = 30;
              if (mod.viewMode === 'clusterdelta' && touchStartY >= mod.height - navStripH) {
                if (mod.navHitboxes && mod.navHitboxes.length > 0) {
                  for (const hb of mod.navHitboxes) {
                    if (touchStartX >= hb.x && touchStartX <= hb.x + hb.w) {
                      if (hb.onClick) hb.onClick(touchStartX, touchStartY);
                      if (this.latestSnapshot) { try { mod.render(this.latestSnapshot); } catch (err) {} }
                      isTouching = false;
                      return;
                    }
                  }
                }
                if (mod._navTrack) {
                  mod._dragMode = 'nav_slider';
                  if (mod._updateNavSliderFromCx) mod._updateNavSliderFromCx(touchStartX);
                  if (this.latestSnapshot) { try { mod.render(this.latestSnapshot); } catch (err) {} }
                  return;
                }
              }

              const rightBoundary = mod.viewMode === 'clusterdelta' ? (mod.width - 70) : (mod.width - 75);
              mod._dragMode = (touchStartX >= rightBoundary) ? 'scale' : 'pan';
            }
          }

          // Double Tap (< 300ms) -> Center to Live Market Price
          const now = Date.now();
          if (now - lastTapTime < 300) {
            if (mod) {
              if (mod.resetZoom) mod.resetZoom();
              else if (mod.centerVertical) mod.centerVertical();
              this.showToast('🎯 Carta Dipusatkan Semula');
            }
            lastTapTime = 0;
            isTouching = false;
            return;
          }
          lastTapTime = now;

        } else if (e.touches.length === 2) {
          isTouching = false;
          isPinching = true;
          didPinchZoom = false;
          initialPinchDist = getPinchDistance(e.touches[0], e.touches[1]);
          twoFingerStartX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
          twoFingerStartY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
          twoFingerCurX = twoFingerStartX;
          twoFingerCurY = twoFingerStartY;
          if (mod) {
            if (type === 'bookmap') {
              startSpan = mod.bmHalfSpan || 4.5;
            } else {
              startZoom = mod.viewMode === 'candlestick' ? (mod.csVerticalScale || 1.0) : (mod.fpUserVerticalZoom || mod.verticalZoom || 1.0);
              startCandleW = mod.candleWidth || 12;
              startCols = mod.cdVisibleCols || 12;
              startFpBars = mod.fpVisibleBars || 10;
              startCsBars = mod.csVisibleBars || 35;
            }
          }
        }
      }, { passive: false });

      // 2. TOUCH MOVE: Silky Smooth 60fps pan and pinch-to-zoom across ALL modules
      canvas.addEventListener('touchmove', (e) => {
        if (e.cancelable) e.preventDefault();
        e.stopPropagation();

        const mod = getMod();
        const rect = canvas.getBoundingClientRect();

        if (e.touches.length === 1 && isTouching && mod) {
          const t = e.touches[0];
          const curX = t.clientX - rect.left;
          const curY = t.clientY - rect.top;
          const dx = curX - touchStartX;
          const dy = curY - touchStartY;

          if (type === 'bookmap') {
            if (mod._dragMode === 'scale') {
              mod.bmHalfSpan = Math.max(1.5, Math.min(15.0, startSpan + dy * 0.025));
            } else {
              const priceSpan = (mod.bmHalfSpan || 4.5) * 2;
              const chartH = Math.max(150, mod.CHART_HEIGHT || canvas.height);
              const dPrice = (dy / chartH) * (priceSpan * 0.85);
              mod.priceOffset = Number((startPriceOffset + dPrice).toFixed(2));

              const histW = Math.max(200, mod.HIST_TIME_W || (canvas.width - 150));
              const dTime = (dx / histW) * (mod.timeWindowMs || 60000) * 1.6;
              const maxBack = (mod.timeWindowMs || 60000) * 5;
              const minForward = -Math.round((mod.timeWindowMs || 60000) * 0.35);
              mod.timeOffsetMs = Math.max(minForward, Math.min(maxBack, Math.round(startTimeOffset + dTime)));
            }
          } else {
            // Footprint / ClusterDelta / Candlestick
            if (mod._dragMode === 'nav_slider') {
              if (mod._updateNavSliderFromCx) mod._updateNavSliderFromCx(curX);
            } else if (mod._dragMode === 'scale') {
              const deltaScale = dy * 0.005;
              if (mod.viewMode === 'candlestick') {
                mod.csVerticalScale = Math.max(0.4, Math.min(3.5, startZoom - deltaScale));
              } else if (mod.viewMode === 'clusterdelta') {
                const newRows = Math.round(startCols + dy * 0.08);
                if (mod.setJalurCount) mod.setJalurCount(newRows);
              } else {
                mod.fpUserVerticalZoom = Math.max(0.4, Math.min(3.5, startZoom - deltaScale));
                mod.verticalZoom = mod.fpUserVerticalZoom;
              }
            } else {
              const priceSpan = Math.max(3.0, (mod.maxPrice - mod.minPrice) || 10.0);
              const chartH = Math.max(150, mod.height - 70);
              const dPrice = (dy / chartH) * (priceSpan * 0.75);
              mod.priceOffset = Number((startPriceOffset + dPrice).toFixed(2));

              // Calculate actual bar width for Lilin / Cluster / Footprint so 1-finger horizontal pan is 1:1 responsive!
              let effectiveBarW = Math.max(24, mod.candleWidth || 45);
              if (mod.viewMode === 'candlestick') {
                effectiveBarW = Math.max(4, (mod.width - 76) / Math.max(10, mod.csVisibleBars || 35));
              } else if (mod.viewMode === 'clusterdelta') {
                effectiveBarW = Math.max(16, (mod.width - 70) / Math.max(6, mod.cdVisibleCols || 12));
              }
              const dBars = Math.round(dx / Math.max(3, effectiveBarW * 0.80));
              mod.barOffset = Math.max(0, startBarOffset + dBars);
            }
          }

          if (this.latestSnapshot) {
            try { mod.render(this.latestSnapshot); } catch (e) {}
          }

        } else if (e.touches.length === 2 && isPinching && mod) {
          twoFingerCurX = (e.touches[0].clientX + e.touches[1].clientX) / 2;
          twoFingerCurY = (e.touches[0].clientY + e.touches[1].clientY) / 2;
          const currentDist = getPinchDistance(e.touches[0], e.touches[1]);
          if (initialPinchDist > 8) {
            const pinchRatio = currentDist / initialPinchDist;
            if (Math.abs(pinchRatio - 1.0) > 0.10) {
              didPinchZoom = true;
            }

            if (type === 'bookmap') {
              const newSpan = startSpan / pinchRatio;
              mod.bmHalfSpan = Math.max(1.5, Math.min(15.0, Number(newSpan.toFixed(2))));
            } else if (mod.viewMode === 'clusterdelta') {
              // Pinch out (pinchRatio > 1) -> fewer columns (bigger cells); Pinch in -> more columns
              const targetCols = Math.round(startCols / pinchRatio);
              if (mod.setJalurCount) mod.setJalurCount(targetCols);
            } else if (mod.viewMode === 'candlestick') {
              // v132.6: True smooth 60fps Lilin [4] pinch-to-zoom (pinch out -> fewer bigger candles, pinch in -> more candles up to 180!)
              const targetBars = Math.round(startCsBars / pinchRatio);
              mod.csVisibleBars = Math.max(10, Math.min(180, targetBars));
            } else {
              // Footprint [3]: Pinch out -> fewer bars (bigger candles) + taller vertical cells
              const newZoom = startZoom * pinchRatio;
              mod.fpUserVerticalZoom = Math.max(0.45, Math.min(3.2, Number(newZoom.toFixed(2))));
              mod.verticalZoom = mod.fpUserVerticalZoom;
              mod.fpVisibleBars = Math.max(4, Math.min(45, Math.round(startFpBars / pinchRatio)));
            }
            if (this.latestSnapshot) {
              try { mod.render(this.latestSnapshot); } catch (e) {}
            }
          }
        }
      }, { passive: false });

      // 3. TOUCH END / CANCEL: Terminate dragging state safely
      const onTouchEnd = (e) => {
        if (e.cancelable) e.preventDefault();

        // 2-Finger Horizontal Swipe Module Swap Detection (blocked if user was pinching to zoom!)
        if (isPinching && !didPinchZoom) {
          const deltaX = twoFingerCurX - twoFingerStartX;
          const deltaY = twoFingerCurY - twoFingerStartY;
          if (Math.abs(deltaX) > 48 && Math.abs(deltaX) > Math.abs(deltaY) * 1.2) {
            if (deltaX < 0) {
              this.cycleViewMode(1); // Swipe left -> Next module
            } else {
              this.cycleViewMode(-1); // Swipe right -> Previous module
            }
          }
        }

        isTouching = false;
        isPinching = false;

        const mod = getMod();
        if (mod) {
          mod._isDragging = false;
          mod._dragMode = null;
        }

        const mouseEvent = new MouseEvent('mouseup', {
          bubbles: true,
          cancelable: true,
          button: 0,
          buttons: 0
        });
        canvas.dispatchEvent(mouseEvent);
        window.dispatchEvent(mouseEvent);
      };

      canvas.addEventListener('touchend', onTouchEnd, { passive: false });
      canvas.addEventListener('touchcancel', onTouchEnd, { passive: false });
    });
  }

  // ==================== V16.0 & V17.0 PRO ENHANCEMENTS METHODS ====================

  takeUniversalScreenshot() {
    let sourceCanvas = null;
    let moduleName = 'Bookmap Heatmap';

    if (this.currentView === 'bookmap') {
      sourceCanvas = this.bookmapCanvas;
      moduleName = 'Bookmap Heatmap';
    } else if (this.currentView === 'clusterdelta') {
      sourceCanvas = this.footprintCanvas;
      moduleName = 'ClusterDelta Profile';
    } else if (this.currentView === 'footprint') {
      sourceCanvas = this.footprintCanvas;
      moduleName = 'Footprint Order Flow';
    } else if (this.currentView === 'candlestick') {
      sourceCanvas = this.footprintCanvas;
      moduleName = 'Candlestick Pro';
    } else {
      sourceCanvas = this.bookmapCanvas || this.footprintCanvas;
      moduleName = 'Order Flow Split';
    }

    if (!sourceCanvas || sourceCanvas.width === 0 || sourceCanvas.height === 0) {
      this.showToast('❌ Kanvas tidak sedia untuk tangkapan skrin.');
      return;
    }

    try {
      const exportCanvas = document.createElement('canvas');
      exportCanvas.width = sourceCanvas.width;
      exportCanvas.height = sourceCanvas.height;
      const ctx = exportCanvas.getContext('2d');

      ctx.drawImage(sourceCanvas, 0, 0);

      const headerHeight = 36;
      ctx.fillStyle = 'rgba(7, 11, 20, 0.88)';
      ctx.fillRect(0, 0, exportCanvas.width, headerHeight);

      const grad = ctx.createLinearGradient(0, headerHeight - 2, exportCanvas.width, headerHeight - 2);
      grad.addColorStop(0, '#00f0ff');
      grad.addColorStop(0.5, '#ffd60a');
      grad.addColorStop(1, '#ff3366');
      ctx.fillStyle = grad;
      ctx.fillRect(0, headerHeight - 2, exportCanvas.width, 2);

      ctx.font = 'bold 12px Inter, -apple-system, sans-serif';
      ctx.fillStyle = '#ffffff';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText('⚡ GRINGGO ORDER FLOW TERMINAL', 14, headerHeight / 2);

      const curPrice = (this.latestSnapshot && this.latestSnapshot.current_price) 
        ? `$${this.latestSnapshot.current_price.toFixed(2)}` 
        : '';
      const curTF = (this.latestSnapshot && this.latestSnapshot.timeframe) || 'M1';
      ctx.font = 'bold 11px "JetBrains Mono", Consolas, monospace';
      ctx.fillStyle = '#ffd60a';
      ctx.fillText(`XAUUSD • ${curTF} • ${moduleName.toUpperCase()} • ${curPrice}`, 240, headerHeight / 2);

      const nowStr = new Date().toLocaleString('en-GB', { 
        year: 'numeric', month: 'short', day: '2-digit', 
        hour: '2-digit', minute: '2-digit', second: '2-digit',
        hour12: false 
      });
      ctx.textAlign = 'right';
      ctx.font = '10px "JetBrains Mono", Consolas, monospace';
      ctx.fillStyle = '#94a3b8';
      ctx.fillText(`${nowStr} UTC+8`, exportCanvas.width - 14, headerHeight / 2);

      const bottomText = 'Auction Market Theory & Order Flow • order-flow-whfl.onrender.com';
      ctx.font = '9.5px "JetBrains Mono", Consolas, monospace';
      const textWidth = ctx.measureText(bottomText).width;
      const pillX = exportCanvas.width - textWidth - 28;
      const pillY = exportCanvas.height - 24;
      ctx.fillStyle = 'rgba(7, 11, 20, 0.80)';
      ctx.fillRect(pillX, pillY, textWidth + 20, 18);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.15)';
      ctx.strokeRect(pillX, pillY, textWidth + 20, 18);
      ctx.fillStyle = '#94a3b8';
      ctx.textAlign = 'left';
      ctx.fillText(bottomText, pillX + 10, pillY + 12);

      const fileSlug = moduleName.toLowerCase().replace(/\s+/g, '-');
      const timeSlug = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19);
      const filename = `gringgo-${fileSlug}-${timeSlug}.png`;

      exportCanvas.toBlob((blob) => {
        if (!blob) return;
        const link = document.createElement('a');
        link.download = filename;
        link.href = URL.createObjectURL(blob);
        link.click();
        URL.revokeObjectURL(link.href);
        this.showToast(`📸 Tangkapan skrin ${moduleName} berjaya dimuat turun!`);
      }, 'image/png');
    } catch (e) {
      console.error('[Screenshot Error]', e);
      this.showToast('Ralat mengambil tangkapan skrin: ' + e.message);
    }
  }

  exportTapeToCSV() { return; } // v132.0: Legacy Tape CSV export purged

  _initSessionStats() {
    try {
      const saved = sessionStorage.getItem('gringgo_session_stats');
      if (saved) {
        this.sessionStats = JSON.parse(saved);
      } else {
        this.sessionStats = { realizedPnl: 0.0, winCount: 0, lossCount: 0, totalTrades: 0 };
      }
    } catch (e) {
      this.sessionStats = { realizedPnl: 0.0, winCount: 0, lossCount: 0, totalTrades: 0 };
    }
    this._updateSessionStatsUI();
  }

  _recordClosedTrade(pnl) {
    if (typeof pnl !== 'number' || isNaN(pnl)) return;
    this.sessionStats.realizedPnl += pnl;
    this.sessionStats.totalTrades += 1;
    if (pnl > 0) this.sessionStats.winCount += 1;
    else if (pnl < 0) this.sessionStats.lossCount += 1;
    try {
      sessionStorage.setItem('gringgo_session_stats', JSON.stringify(this.sessionStats));
    } catch (e) {}
    this._updateSessionStatsUI();
  }

  _updateSessionStatsUI() {
    const elPnl = document.getElementById('txtSessionPnl');
    const elWr = document.getElementById('txtSessionWinRate');
    if (!elPnl || !elWr) return;
    const pnl = this.sessionStats.realizedPnl || 0.0;
    const sign = pnl >= 0 ? '+' : '-';
    elPnl.textContent = `${sign}$${Math.abs(pnl).toFixed(2)}`;
    elPnl.style.color = pnl >= 0 ? '#22c55e' : '#ef4444';

    const total = this.sessionStats.totalTrades || 0;
    const wins = this.sessionStats.winCount || 0;
    const wr = total > 0 ? Math.round((wins / total) * 100) : 0;
    elWr.textContent = `WR: ${wr}% (${wins}/${total})`;
  }

  _setupLotCalculator() {
    const modal = document.getElementById('lotCalcModal');
    const btnOpen = document.getElementById('btnOpenLotCalc');
    const btnClose = document.getElementById('btnCloseLotCalc');
    const inputRisk = document.getElementById('calcInputRiskUsd');
    const inputPips = document.getElementById('calcInputSlPips');
    const lblDist = document.getElementById('lblCalcSlDistDollars');
    const resLot = document.getElementById('calcResultLot');
    const resLoss = document.getElementById('calcLossUsd');
    const resProfit = document.getElementById('calcProfitUsd');
    const btnApply = document.getElementById('btnApplyCalculatedLot');

    if (!modal) return;

    const calc = () => {
      const risk = Math.max(1, parseFloat(inputRisk ? inputRisk.value : 50) || 50);
      const pips = Math.max(5, parseFloat(inputPips ? inputPips.value : 30) || 30);
      const dollarsMove = pips * 0.10; // 1 pip = $0.10 on XAUUSD
      if (lblDist) lblDist.textContent = `${pips} pip = $${dollarsMove.toFixed(2)}`;

      const calculatedLot = Math.max(0.01, Math.min(20.0, risk / (dollarsMove * 100)));
      const roundedLot = Math.round(calculatedLot * 100) / 100;

      if (resLot) resLot.textContent = `${roundedLot.toFixed(2)} LOT`;
      if (resLoss) resLoss.textContent = `-$${risk.toFixed(2)}`;
      if (resProfit) resProfit.textContent = `+$${(risk * 2).toFixed(2)}`;
      return roundedLot;
    };

    if (btnOpen) {
      btnOpen.addEventListener('click', () => {
        modal.style.display = 'flex';
        calc();
      });
    }

    if (btnClose) {
      btnClose.addEventListener('click', () => {
        modal.style.display = 'none';
      });
    }

    document.querySelectorAll('.calc-preset-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.calc-preset-btn').forEach(b => {
          b.classList.remove('active');
          b.style.borderColor = '#1e293b';
          b.style.color = '#cbd5e1';
        });
        btn.classList.add('active');
        btn.style.borderColor = '#ffd60a';
        btn.style.color = '#ffd60a';
        if (inputRisk) inputRisk.value = btn.dataset.val;
        calc();
      });
    });

    if (inputRisk) inputRisk.addEventListener('input', calc);
    if (inputPips) inputPips.addEventListener('input', calc);

    if (btnApply) {
      btnApply.addEventListener('click', () => {
        const lot = calc();
        this.selectedLot = lot;
        if (this.inputLot) this.inputLot.value = lot;
        const inputFast = document.getElementById('inputFastLot');
        if (inputFast) inputFast.value = lot;
        this._updateRRPreview();
        modal.style.display = 'none';
        this.showToast(`✅ Saiz lot ${lot.toFixed(2)} telah diterapkan ke panel dagangan!`);
      });
    }
  }

  openSignalsTab() {
    const tabBtn = document.getElementById('tabBtnSignals');
    if (tabBtn) tabBtn.click();
    if (this.isDockCollapsed) this.toggleBottomDock(false);
    this.showToast('📡 Modul Rekod Isyarat (Win/Loss) Dibuka');
  }

  _initSignalsTracker() {
    // v118.4: Zero browser cache for Signal Journal — Server is the 100% single source of truth!
    try {
      localStorage.removeItem('gringgo_signals_journal');
      localStorage.removeItem('gringgo_signals_reset_ts');
    } catch (e) {}
    this._signalsResetTime = 0;
    this.signalsList = [];
    this._initAutoTradeControls();
    this._renderSignalsUI();
    this._fetchServerSignals();
  }

  _applyRemoteSignalReset(serverResetTsSec, silent = false, serverSignals = null) {
    const srvSec = parseFloat(serverResetTsSec || 0);
    if (!srvSec || srvSec <= 0) return false;
    const srvMs = Math.floor(srvSec * 1000);
    if (srvMs > (this._signalsResetTime || 0) + 500) {
      const hadSignals = Array.isArray(this.signalsList) && this.signalsList.length > 0;
      this._signalsResetTime = srvMs;
      if (Array.isArray(serverSignals) && serverSignals.length === 0) {
        this.signalsList = [];
      } else if (Array.isArray(this.signalsList)) {
        const srvIds = Array.isArray(serverSignals) ? new Set(serverSignals.map(x => x && x.id).filter(Boolean)) : null;
        this.signalsList = this.signalsList.filter(s => ((s.timestamp || 0) > srvMs) || (srvIds && srvIds.has(s.id)));
      } else {
        this.signalsList = [];
      }
      if (this.bookmap && Array.isArray(this.bookmap._bmSignalsHistory)) {
        this.bookmap._bmSignalsHistory = this.bookmap._bmSignalsHistory.filter(s => ((s.timestamp || 0) * 1000) > srvMs);
      }
      if (this.footprint && this.footprint._emittedFpSignals) {
        this.footprint._emittedFpSignals.clear();
      }
      this._renderSignalsUI();
      if (!silent && hadSignals) {
        this.showToast('🔄 Rekod isyarat telah diset semula secara berpusat di semua pelayan!');
      }
      return true;
    }
    return false;
  }

  async _fetchServerSignals() {
    if (this.userAllowSignals === false) return;
    try {
      const res = await fetch('/api/signals');
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.allow_signals === false) {
        this._applyUserSignalPermission(false);
        return;
      }
      if (data && data.auto_trade) {
        this._syncAutoTradeUI(data.auto_trade);
      }
      if (data && data.signals_reset_ts) {
        this._applyRemoteSignalReset(data.signals_reset_ts, true, Array.isArray(data.signals) ? data.signals : null);
      }
      if (data && Array.isArray(data.signals)) {
        if (data.signals.length === 0) {
          this.signalsList = [];
          this._renderSignalsUI();
        } else {
          this._evaluateSignals({ bookmap_signals: data.signals, auto_trade: data.auto_trade, signals_reset_ts: data.signals_reset_ts });
        }
      }
    } catch (e) {}
  }

  _saveSignals() {
    // v118.4: Intentionally disabled — signals are stored exclusively on the server (no browser cache)
  }

  addSignal({ id, type, direction, entryPrice, slPrice, initialSlPrice, tpPrice, tp1, tp2, tp3, tp4, tp5, zone, timestamp, closedAt, closePrice, status, resultPips, highestTPTier, isBEActive, fromBackend = false, slPips = 50, tpPips = 50, moduleTier = '', isSwing = false, cashflowMode = false, cashflowPlan = '', partialTp1Locked = false, partialBankedPips = 0, bePrice = null, isClosed = false }) {
    if (this.userAllowSignals === false || window.userAllowSignals === false) return;
    if (type) {
      type = String(type)
        .replace(/1D \(DAILY\) SUPPLY/g, 'D1 SNR RESISTANCE')
        .replace(/1D \(DAILY\) DEMAND/g, 'D1 SNR SUPPORT')
        .replace(/H8 SND SUPPLY/g, 'H8 SNR RESISTANCE')
        .replace(/H8 SND DEMAND/g, 'H8 SNR SUPPORT')
        .replace(/H4 SND SUPPLY/g, 'H4 SNR RESISTANCE')
        .replace(/H4 SND DEMAND/g, 'H4 SNR SUPPORT')
        .replace(/VAH 70% VALUE SUPPLY/g, 'H1 SNR RESISTANCE')
        .replace(/VAL 70% VALUE DEMAND/g, 'H1 SNR SUPPORT')
        .replace(/LONDON HIGH SUPPLY/g, 'H1 SNR RESISTANCE')
        .replace(/LONDON LOW DEMAND/g, 'H1 SNR SUPPORT')
        .replace(/ASIAN HIGH SUPPLY/g, 'M30 SNR RESISTANCE')
        .replace(/ASIAN LOW DEMAND/g, 'M30 SNR SUPPORT')
        .replace(/SND SUPPLY/g, 'SNR RESISTANCE')
        .replace(/SND DEMAND/g, 'SNR SUPPORT')
        .replace(/SUPPLY/g, 'SNR RESISTANCE')
        .replace(/DEMAND/g, 'SNR SUPPORT');
    }
    if (!entryPrice || entryPrice <= 0) return;
    const now = Date.now();
    const sigTs = (timestamp && timestamp > 1000000000) ? (timestamp < 10000000000 ? timestamp * 1000 : timestamp) : now;
    const sigId = id || `SIG-${now.toString().slice(-4)}`;

    // Anti-duplication guard: Block exact ID OR cross-server triplicate signal (same direction & category within 120s and ±$3.00)
    const incomingSwing = Boolean(isSwing || String(sigId).startsWith('swg_') || String(moduleTier || '').toUpperCase() === 'SWING_H4_H1');
    if (this.signalsList && this.signalsList.some(s => {
      if (s.id === sigId) return true;
      const existSwing = Boolean(s.is_swing || s.isSwing || String(s.id || '').startsWith('swg_') || String(s.module_tier || s.moduleTier || '').toUpperCase() === 'SWING_H4_H1');
      if (existSwing !== incomingSwing) return false;
      const sTs = s.timestamp || 0;
      const sPrice = s.entryPrice || 0;
      return (s.direction === direction.toUpperCase() && Math.abs(sigTs - sTs) < 120000 && Math.abs(entryPrice - sPrice) <= 3.00);
    })) return;

    const newDir = direction.toUpperCase();
    const cleanZone = (zone || type || '').replace(/^[^\w\s]+/, '').trim();
    if (!fromBackend && this.signalsList && this.signalsList.length > 0) {
      // Only guard against fresh signals in the last 90 seconds so old ACTIVE signals NEVER deadlock the 500-signal journal
      const isDuplicateRecent = this.signalsList.some(s => {
        if (!s.timestamp || Math.abs(sigTs - s.timestamp) > 90000) return false;
        if (s.direction !== newDir) return (s.status === 'ACTIVE' && Math.abs(sigTs - s.timestamp) < 45000);
        const existZone = (s.zone || s.type || '').replace(/^[^\w\s]+/, '').trim();
        return existZone && cleanZone && (existZone === cleanZone || existZone.includes(cleanZone));
      });
      if (isDuplicateRecent) return;
    }

    const isBuy = newDir === 'BUY';
    const defaultInitSl = +(isBuy ? entryPrice - 5.00 : entryPrice + 5.00).toFixed(2);
    const rawSl = initialSlPrice || slPrice || defaultInitSl;
    const finalSl = (rawSl && Math.abs(rawSl - entryPrice) >= 0.50) ? +parseFloat(rawSl).toFixed(2) : defaultInitSl;
    const finalTp1 = tp1 || tpPrice || +(isBuy ? entryPrice + 5.00 : entryPrice - 5.00).toFixed(2);
    const finalTp2 = tp2 || +(isBuy ? entryPrice + 10.00 : entryPrice - 10.00).toFixed(2);
    const finalTp3 = tp3 || +(isBuy ? entryPrice + 15.00 : entryPrice - 15.00).toFixed(2);
    const finalTp4 = tp4 || +(isBuy ? entryPrice + 20.00 : entryPrice - 20.00).toFixed(2);
    const finalTp5 = tp5 || +(isBuy ? entryPrice + 25.00 : entryPrice - 25.00).toFixed(2);

    const dNow = new Date(sigTs);
    const pad = (n) => String(n).padStart(2, '0');
    const curDateStr = `${pad(dNow.getDate())}/${pad(dNow.getMonth() + 1)}/${dNow.getFullYear()}`;
    const curTimeStr = dNow.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', second:'2-digit'});

    // Normalize backend status ('TP1_HIT', 'SL_HIT', 'BE_HIT') to journal UI status ('WIN (TP1)', 'LOSS', 'BE', 'ACTIVE')
    let normStatus = 'ACTIVE';
    let normTier = highestTPTier || 0;
    let normPips = typeof resultPips === 'number' ? resultPips : 0.0;
    let normClosePrice = null;
    if (status && typeof status === 'string') {
      if (status === 'TP1_LOCKED_60') {
        normTier = Math.max(normTier, 1);
        normStatus = 'WIN (TP1 60% LOCKED)';
        normPips = (typeof resultPips === 'number' && !isNaN(resultPips) && resultPips > 0) ? resultPips : +(Math.abs(parseFloat(finalTp1) - entryPrice) * 10 * 0.6).toFixed(1);
        normClosePrice = parseFloat(finalTp1);
      } else if (status === 'WIN_CASHFLOW_TP1') {
        normTier = Math.max(normTier, 1);
        normStatus = 'WIN (CASHFLOW 60% + BE)';
        normPips = (typeof resultPips === 'number' && !isNaN(resultPips) && resultPips > 0) ? resultPips : +(Math.abs(parseFloat(finalTp1) - entryPrice) * 10 * 0.6 + 3.2).toFixed(1);
        normClosePrice = closePrice || +(isBuy ? entryPrice + 0.80 : entryPrice - 0.80).toFixed(2);
      } else if (status === 'WIN_CASHFLOW_TP2') {
        normTier = Math.max(normTier, 2);
        normStatus = 'WIN (CASHFLOW TP2)';
        normPips = (typeof resultPips === 'number' && !isNaN(resultPips) && resultPips > 0) ? resultPips : +(Math.abs(parseFloat(finalTp1) - entryPrice) * 10).toFixed(1);
        normClosePrice = closePrice || parseFloat(finalTp1);
      } else if (status.startsWith('TP') && status.endsWith('_HIT')) {
        const tNum = parseInt(status.replace('TP', '').replace('_HIT', ''), 10) || 1;
        normTier = Math.max(normTier, tNum);
        normStatus = normTier >= 20 ? 'WIN (TP20 - 1000p JACKPOT)' : `WIN (TP${normTier})`;
        normPips = (cashflowMode && typeof resultPips === 'number' && !isNaN(resultPips) && resultPips > 0) ? resultPips : (normTier * 50.0);
        normClosePrice = closePrice || +(isBuy ? entryPrice + (normTier * 5.0) : entryPrice - (normTier * 5.0)).toFixed(2);
      } else if (status.startsWith('WIN')) {
        normStatus = status;
        if (typeof resultPips === 'number' && !isNaN(resultPips)) normPips = resultPips;
      } else if (status === 'SL_HIT' || status === 'LOSS') {
        normStatus = 'LOSS';
        // v130.0: Preserve exact dynamic SL pips (-60p H1/Intraday, -75p H4/H8/D1) instead of hardcoded -50!
        const calcSlPips = -Math.round(Math.abs(entryPrice - parseFloat(finalSl)) * 10 * 10) / 10;
        normPips = (typeof resultPips === 'number' && !isNaN(resultPips) && resultPips < 0)
          ? resultPips
          : (calcSlPips < 0 ? calcSlPips : -60.0);
        normClosePrice = parseFloat(finalSl);
      } else if (status === 'BE_HIT' || status === 'BE') {
        normStatus = 'BE';
        normPips = 0.0;
        normClosePrice = parseFloat(entryPrice.toFixed(2));
      } else if (status === 'EXPIRED' || status === 'EXPIRED_TIMEOUT') {
        normStatus = 'EXPIRED';
        normPips = (typeof resultPips === 'number' && !isNaN(resultPips)) ? resultPips : 0.0;
      } else if (status === 'EXPIRED_STALE') {
        normStatus = 'EXPIRED (STALE)';
        normPips = 0.0;
      } else if (status === 'EXPIRED_STRUCTURE') {
        normStatus = 'EXPIRED (STRUKTUR)';
        normPips = 0.0;
      } else if (status === 'INVALID_PARAMS') {
        normStatus = 'INVALID';
        normPips = 0.0;
      }
    }

    const tierU = String(moduleTier || '').toUpperCase();
    const idStrCf = String(sigId || '').toLowerCase();
    const isCf = Boolean(
      cashflowMode ||
      idStrCf.startsWith('swg_') || idStrCf.startsWith('dj_') || idStrCf.startsWith('cta_') ||
      idStrCf.startsWith('nysb_') || idStrCf.startsWith('wkb_') || idStrCf.startsWith('pdh_') ||
      idStrCf.startsWith('asb_') || idStrCf.startsWith('snd_') || idStrCf.startsWith('mob_') ||
      idStrCf.startsWith('maf1_') || idStrCf.startsWith('maf4_') || idStrCf.startsWith('vpe1_') ||
      idStrCf.startsWith('vpe4_') || idStrCf.startsWith('orb9_') || idStrCf.startsWith('ste1_') ||
      idStrCf.startsWith('sopmtf_') || idStrCf.startsWith('aisnr_') || idStrCf.startsWith('inst_') ||
      idStrCf.startsWith('crtfvg_') || idStrCf.startsWith('aip_') ||
      ['SWING_H4_H1', 'DOJI_ORIGIN_A+', 'CTA_SQUEEZE_H1', 'NY_SILVER_BULLET', 'WEEKLY_BREAKOUT_H1', 'PDH_PDL_BREAKOUT_H1', 'ASIAN_BOX_M30', 'ORB_9AM_MYT', 'SND_RBR_DBD_H1', 'MARUBOZU_OB_H1', 'MA_FRACTAL_H1', 'MA_FRACTAL_H4', 'VP_ESCAPE_H1', 'VP_ESCAPE_H4', 'STOCH_EMA_H1', 'SOP_GRINGGO_MTF', 'AI_PRECISION_SNR', 'INSTITUTIONAL_SMC_WYCKOFF', 'SMC_CRT_FVG', 'AI_PRECISION_A+', 'AI_PRECISION_A'].includes(tierU)
    );
    const tp1DistP = Math.round(Math.abs(parseFloat(finalTp1) - entryPrice) * 10);
    const effCfPlan = cashflowPlan || (isCf ? `Tutup 60% @ TP1 ($${parseFloat(finalTp1).toFixed(2)} / +${tp1DistP}p) → BE +8p → 40% Runner ke TP2 $${parseFloat(finalTp2).toFixed(2)} / TP3 $${parseFloat(finalTp3).toFixed(2)}` : '');

    // v204.1 INVARIANT: NEVER allow status === 'ACTIVE' with isClosed === true (causes frozen +0.0 pip SEDANG JALAN!)
    const finalIsClosed = (normStatus === 'ACTIVE')
      ? false
      : Boolean(isClosed || ['LOSS', 'BE', 'EXPIRED', 'WIN (CASHFLOW 60% + BE)', 'WIN (CASHFLOW TP2)', 'WIN (TP3)', 'EXPIRED (STALE)', 'EXPIRED (STRUKTUR)', 'INVALID'].includes(normStatus));

    const newSig = {
      id: sigId,
      timestamp: sigTs,
      dateStr: curDateStr,
      timeStr: curTimeStr,
      dateTimeStr: `${curDateStr} ${curTimeStr}`,
      type: type || '🎯 Quad-Confluence Signal',
      direction: newDir,
      entryPrice: parseFloat(entryPrice.toFixed(2)),
      slPrice: parseFloat(finalSl),
      initialSlPrice: parseFloat(finalSl),
      slPips: Math.round(Math.abs(entryPrice - parseFloat(finalSl)) * 10) || slPips || 60,
      tpPrice: parseFloat(finalTp1),
      tp1: parseFloat(finalTp1),
      tp2: parseFloat(finalTp2),
      tp3: parseFloat(finalTp3),
      tp4: parseFloat(finalTp4),
      tp5: parseFloat(finalTp5),
      zone: zone || type || '',
      module_tier: moduleTier || '',
      moduleTier: moduleTier || '',
      is_swing: incomingSwing,
      isSwing: incomingSwing,
      cashflowMode: isCf,
      cashflowPlan: effCfPlan,
      partialTp1Locked: Boolean(partialTp1Locked || normTier >= 1 && isCf),
      partialBankedPips: Number(partialBankedPips || 0),
      bePrice: bePrice || (isCf && (isBEActive || normTier >= 1) ? +(isBuy ? entryPrice + 0.80 : entryPrice - 0.80).toFixed(2) : null),
      isClosed: finalIsClosed,
      status: normStatus,
      highestTPTier: normTier,
      isBEActive: !!isBEActive || normTier >= 1 || normStatus === 'BE',
      resultPips: normPips,
      floatingPips: (typeof resultPips === 'number' && !isNaN(resultPips)) ? resultPips : 0.0,
      closedAt: closedAt ? (closedAt < 10000000000 ? closedAt * 1000 : closedAt) : (normStatus !== 'ACTIVE' ? (sigTs + Math.max(1, normTier) * 180000) : null),
      closePrice: closePrice || normClosePrice
    };

    if (!this.signalsList) this.signalsList = [];
    this.signalsList.unshift(newSig);
    this.signalsList.sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0));
    if (this.signalsList.length > 500) this.signalsList = this.signalsList.slice(0, 500);
    this._saveSignals();
    this._renderSignalsUI();
    if (!window.isAppSignalAllowed || window.isAppSignalAllowed(newSig)) {
      this.showToast(`📡 Isyarat Baharu: ${newSig.direction} @ $${newSig.entryPrice.toFixed(2)} (SL: $${newSig.slPrice.toFixed(2)}, TP: $${newSig.tpPrice.toFixed(2)})`);
      if (this.audioEnabled) this.playInstitutionalChime('SWEEP');
    }
  }

  _evaluateSignals(s) {
    if (!s || this.userAllowSignals === false || window.userAllowSignals === false) return;

    // v118.2 Cross-Server & Cross-Browser Instant Reset Sync
    if (s.signals_reset_ts) {
      this._applyRemoteSignalReset(s.signals_reset_ts, false, Array.isArray(s.bookmap_signals) ? s.bookmap_signals : null);
    }

    // v103.0 Multi-User Isolation: Per-user Auto-Trade state is synced via authenticated /api/autotrade/status & /api/signals (never overwritten by global WebSocket broadcast)

    // v202.0: Normalize ALL backend statuses into consistent frontend statuses so closed signals NEVER show as frozen 'SEDANG JALAN'!
    const mapBackendStatus = (rawSt) => {
      const u = String(rawSt || 'ACTIVE').toUpperCase().trim();
      if (u === 'SL_HIT' || u === 'LOSS') return 'LOSS';
      if (u === 'BE_HIT' || u === 'BE') return 'BE';
      if (u === 'EXPIRED_TIMEOUT' || u === 'EXPIRED') return 'EXPIRED';
      if (u === 'TP1_LOCKED_60') return 'WIN (TP1 60% LOCKED)';
      if (u === 'WIN_CASHFLOW_TP1') return 'WIN (CASHFLOW 60% + BE)';
      if (u === 'WIN_CASHFLOW_TP2') return 'WIN (CASHFLOW TP2)';
      const mTp = u.match(/^TP(\d+)_HIT$/);
      if (mTp) return `WIN (TP${mTp[1]})`;
      if (u.startsWith('WIN')) return rawSt;
      return 'ACTIVE';
    };

    // 1. Auto-Sync Confirmed Signals from Backend Engine
    if (s.bookmap_signals && Array.isArray(s.bookmap_signals)) {
      for (const bs of s.bookmap_signals) {
        // Guard against ingesting old signals generated before user reset
        if (this._signalsResetTime && bs.timestamp && (bs.timestamp * 1000 <= this._signalsResetTime)) {
          continue;
        }
        if (!this.signalsList.some(sig => sig.id === bs.id)) {
          let sigType = bs.type;
          const isSniperId = String(bs.id || '').startsWith('snp_') || String(bs.module_tier || '').toUpperCase() === 'SNIPER_S++';
          const isAiPrecId = String(bs.id || '').startsWith('aip_') || String(bs.module_tier || '').toUpperCase().startsWith('AI_PRECISION');
          const isSwingId = Boolean(bs.is_swing) || String(bs.id || '').startsWith('swg_') || String(bs.module_tier || '').toUpperCase() === 'SWING_H4_H1';
          const isDojiOriginId = String(bs.id || '').startsWith('dj_') || String(bs.module_tier || '').toUpperCase() === 'DOJI_ORIGIN_A+';
          const isCtaId = String(bs.id || '').startsWith('cta_') || String(bs.module_tier || '').toUpperCase() === 'CTA_SQUEEZE_H1';
          const isWeeklyBoId = String(bs.id || '').startsWith('wkb_') || String(bs.module_tier || '').toUpperCase() === 'WEEKLY_BREAKOUT_H1';
          const isPdhBoId = String(bs.id || '').startsWith('pdh_') || String(bs.module_tier || '').toUpperCase() === 'PDH_PDL_BREAKOUT_H1';
          const isAsianBoId = String(bs.id || '').startsWith('asb_') || String(bs.module_tier || '').toUpperCase() === 'ASIAN_BOX_M30';
          const isSndId = String(bs.id || '').startsWith('snd_') || String(bs.module_tier || '').toUpperCase() === 'SND_RBR_DBD_H1';
          const isMobId = String(bs.id || '').startsWith('mob_') || String(bs.module_tier || '').toUpperCase() === 'MARUBOZU_OB_H1';
          const isMafId = String(bs.id || '').startsWith('maf1_') || String(bs.id || '').startsWith('maf4_') || String(bs.module_tier || '').toUpperCase().startsWith('MA_FRACTAL_');
          const isVpeId = String(bs.id || '').startsWith('vpe1_') || String(bs.id || '').startsWith('vpe4_') || String(bs.module_tier || '').toUpperCase().startsWith('VP_ESCAPE_');
          const isOrb9Id = String(bs.id || '').startsWith('orb9_') || String(bs.module_tier || '').toUpperCase() === 'ORB_9AM_MYT';
          const isSte1Id = String(bs.id || '').startsWith('ste1_') || String(bs.module_tier || '').toUpperCase() === 'STOCH_EMA_H1';
          const isSopMtfId = String(bs.id || '').startsWith('sopmtf_') || String(bs.module_tier || '').toUpperCase() === 'SOP_GRINGGO_MTF';
          const isNysbId = String(bs.id || '').startsWith('nysb_') || String(bs.module_tier || '').toUpperCase() === 'NY_SILVER_BULLET';
          if (isSniperId && (!sigType || !sigType.includes('SNIPER'))) {
            sigType = `💎 [SNIPER S++ ZERO-FLOAT] ${bs.zone || 'HTF SNR'}`;
          } else if (isWeeklyBoId) {
            if (!sigType || !sigType.includes('[WEEKLY')) {
              sigType = `👑 [WEEKLY PWH/PWL H1] ${bs.zone || 'WEEKLY BREAKOUT'}`;
            }
          } else if (isPdhBoId) {
            if (!sigType || !sigType.includes('[PDH/PDL')) {
              sigType = `📅 [PDH/PDL BREAKOUT H1] ${bs.zone || 'DAILY BREAKOUT'}`;
            }
          } else if (isAsianBoId) {
            if (!sigType || !sigType.includes('[ASIAN')) {
              sigType = `🌏 [ASIAN BOX M30] ${bs.zone || 'ASIAN BREAKOUT'}`;
            }
          } else if (isSndId) {
            if (!sigType || !sigType.includes('[SND')) {
              sigType = `🧱 [SND RBR/DBD H1] ${bs.zone || 'FRESH SND'}`;
            }
          } else if (isMobId) {
            if (!sigType || !sigType.includes('[MARUBOZU')) {
              sigType = `⚡ [MARUBOZU OB H1] ${bs.zone || 'MARUBOZU RIDE'}`;
            }
          } else if (isMafId) {
            if (!sigType || !sigType.includes('[MA FRACTAL')) {
              sigType = `🌀 [MA FRACTAL] ${bs.zone || 'EMA + FRACTAL'}`;
            }
          } else if (isVpeId) {
            if (!sigType || !sigType.includes('[VP ESCAPE')) {
              sigType = `📊 [VP ESCAPE] ${bs.zone || 'VAH/VAL ESCAPE'}`;
            }
          } else if (isOrb9Id) {
            if (!sigType || !sigType.includes('[ORB 9 PAGI')) {
              sigType = `🌅 [ORB 9 PAGI MYT] ${bs.zone || 'SHANGHAI OPEN'}`;
            }
          } else if (isSte1Id) {
            if (!sigType || !sigType.includes('[STOCH-EMA')) {
              sigType = `🎯 [STOCH-EMA H1] ${bs.zone || 'STOCH(12,3,6) + EMA10/20'}`;
            }
          } else if (isSopMtfId) {
            if (!sigType || !sigType.includes('[SOP GRINGGO')) {
              sigType = `🛡️ [SOP GRINGGO MTF] ${bs.zone || 'H1→M15→M5'}`;
            }
          } else if (isCtaId) {
            if (!sigType || !sigType.includes('[CTA')) {
              sigType = `💥 [CTA SQUEEZE H1] ${bs.zone || 'DONCHIAN-20'}`;
            }
          } else if (isNysbId) {
            if (!sigType || !sigType.includes('[NY SILVER')) {
              sigType = `⚡ [NY SILVER BULLET] ${bs.zone || 'M5 FVG'}`;
            }
          } else if (isSwingId) {
            if (!sigType || !sigType.includes('[SWING')) {
              sigType = `🦅 [SWING H4→H1] ${bs.active_strategy_name || bs.zone || 'HTF PULLBACK'}`;
            }
          } else if (isDojiOriginId) {
            if (!sigType || !sigType.includes('[DOJI')) {
              sigType = `🎯 [DOJI M15→M5→M1] ${bs.zone || '3-STEP ORIGIN'}`;
            }
          } else if (isAiPrecId) {
            if (!sigType || !sigType.includes('AI PRECISION')) {
              sigType = `🧠 [AI PRECISION] ${bs.active_strategy_name || bs.zone || 'INSTITUTIONAL'}`;
            }
          } else if (!sigType || ['ICEBERG BID ABSORPTION', 'TRAPPED SELLERS AT LOW', 'ICEBERG ASK ABSORPTION', 'TRAPPED BUYERS AT HIGH', 'BULLISH CVD DIVERGENCE', 'BEARISH CVD DIVERGENCE', 'LIQUIDITY RAID & SWEEP'].includes(sigType) || (!sigType.includes('[SNIPER') && !sigType.includes('[AI PRECISION') && !sigType.includes('[SWING') && !sigType.includes('[WEEKLY') && !sigType.includes('[CTA') && !sigType.includes('[NY SILVER') && !sigType.includes('[DOJI') && !sigType.includes('[5-MODUL') && !sigType.includes('[BOOKMAP') && !sigType.includes('[SNR VALID]') && !sigType.includes('[LILIN') && !sigType.includes('[DOM') && !sigType.includes('[FOOTPRINT]') && !sigType.includes('[CLUSTER]') && !sigType.includes('[KONFLUENS'))) {
            if (bs.zone) {
              sigType = `🎯 [BOOKMAP] ${bs.zone}`;
            } else if (sigType) {
              sigType = `🎯 [BOOKMAP] ${sigType}`;
            } else {
              sigType = `🎯 [BOOKMAP] DEMAND/SUPPLY`;
            }
          } else if (!sigType.startsWith('💥') && !sigType.startsWith('🦅') && !sigType.startsWith('🧠') && !sigType.startsWith('💎') && !sigType.startsWith('👑') && !sigType.startsWith('⭐') && !sigType.startsWith('🎯') && !sigType.startsWith('🏆') && !sigType.startsWith('⚡')) {
            sigType = `🎯 ${sigType}`;
          }
          this.addSignal({
            id: bs.id,
            type: sigType,
            direction: bs.direction,
            entryPrice: bs.price,
            slPrice: bs.initial_sl || bs.sl,
            initialSlPrice: bs.initial_sl || bs.sl,
            tpPrice: bs.tp1,
            tp1: bs.tp1,
            tp2: bs.tp2,
            tp3: bs.tp3,
            tp4: bs.tp4,
            tp5: bs.tp5,
            zone: bs.zone,
            timestamp: bs.timestamp,
            closedAt: bs.closed_at,
            closePrice: bs.close_price,
            status: mapBackendStatus(bs.status),
            resultPips: bs.result_pips,
            floatingPips: typeof bs.result_pips === 'number' ? bs.result_pips : 0,
            highestTPTier: bs.highest_tp_tier,
            isBEActive: bs.is_be_active,
            fromBackend: true,
            slPips: bs.sl_pips || (bs.price && (bs.initial_sl || bs.sl) ? Math.round(Math.abs(bs.price - (bs.initial_sl || bs.sl)) * 10) : 60),
            tpPips: 50,
            moduleTier: bs.module_tier || '',
            isSwing: isSwingId,
            cashflowMode: Boolean(bs.cashflow_mode),
            cashflowPlan: bs.cashflow_plan || '',
            partialTp1Locked: Boolean(bs.partial_tp1_locked),
            partialBankedPips: Number(bs.partial_banked_pips || 0),
            bePrice: bs.be_sl || null,
            isClosed: Boolean(bs.is_closed)
          });
        } else {
          // v202.0: Full Live Sync from Backend into existing journal rows (SL_HIT, BE_HIT, TP1/TP2/TP3, EXPIRED_TIMEOUT & live pips!)
          const existSig = this.signalsList.find(sig => sig.id === bs.id);
          if (existSig) {
            const wasLocked = Boolean(existSig.partialTp1Locked);
            const normSt = mapBackendStatus(bs.status);
            if (bs.cashflow_mode) existSig.cashflowMode = true;
            if (bs.cashflow_plan) existSig.cashflowPlan = bs.cashflow_plan;
            if (bs.partial_tp1_locked) {
              existSig.partialTp1Locked = true;
              existSig.partialBankedPips = Number(bs.partial_banked_pips || existSig.partialBankedPips || 0);
              existSig.isBEActive = true;
              if (bs.be_sl) existSig.bePrice = bs.be_sl;
            }
            if (normSt !== 'ACTIVE') {
              existSig.status = normSt;
              if (typeof bs.result_pips === 'number') existSig.resultPips = bs.result_pips;
              if (bs.close_price) existSig.closePrice = bs.close_price;
              if (bs.closed_at) existSig.closedAt = bs.closed_at * (bs.closed_at < 1e12 ? 1000 : 1);
              if (bs.highest_tp_tier) existSig.highestTPTier = Math.max(existSig.highestTPTier || 0, Number(bs.highest_tp_tier));
              if (bs.is_closed || normSt === 'LOSS' || normSt === 'BE' || normSt === 'EXPIRED' || normSt === 'WIN (CASHFLOW 60% + BE)' || normSt === 'WIN (CASHFLOW TP2)' || normSt === 'WIN (TP3)') {
                existSig.isClosed = true;
              }
            }
            if (!wasLocked && existSig.partialTp1Locked) {
              this.showToast(`🛡️ CASHFLOW TP1 DICAPAI (#${existSig.id})! 60% Lot dikunci profit (+${existSig.partialBankedPips}p) • SL → BE (+8p) • 40% Runner ke TP2/TP3!`);
              if (this.audioEnabled) this.playInstitutionalChime('BUY');
            }
          }
        }
      }
    }

    if (!this.signalsList || this.signalsList.length === 0) return;
    const curPrice = s.last_price || s.ask || s.bid || 0;
    if (!curPrice) return;

    let hasChange = false;

    this.signalsList.forEach(sig => {
      const isBuy = sig.direction === 'BUY';
      const entry = sig.entryPrice;
      const trueInitSl = +(isBuy ? entry - 5.00 : entry + 5.00).toFixed(2);
      if (!sig.initialSlPrice || Math.abs(sig.initialSlPrice - entry) < 0.05) {
        sig.initialSlPrice = (sig.slPrice && Math.abs(sig.slPrice - entry) >= 0.50) ? sig.slPrice : trueInitSl;
      }
      sig.slPrice = sig.initialSlPrice;

      // v204.1 Self-Heal: If an old cached row had status === 'ACTIVE' with isClosed === true, unlock it so floating pips & TP/SL run live!
      if (sig.status === 'ACTIVE' && sig.isClosed) {
        sig.isClosed = false;
        hasChange = true;
      }

      // Do not mutate signals that have already finalized
      if (sig.isClosed || sig.status === 'LOSS' || sig.status === 'SL_HIT' || sig.status === 'BE' || sig.status === 'BE_HIT' || sig.status === 'EXPIRED' || sig.status === 'EXPIRED_TIMEOUT' || sig.status === 'WIN (CASHFLOW 60% + BE)' || sig.status === 'WIN (CASHFLOW TP2)') return;

      const gainPips = isBuy ? (curPrice - entry) * 10 : (entry - curPrice) * 10;
      sig.floatingPips = parseFloat(gainPips.toFixed(1));

      // v162.0 CASHFLOW HIGH-WR CLIENT TRACKER (60% @ TP1 +1.0R + BE +8p + 40% Runner)
      if (sig.cashflowMode) {
        const sigSlPips = Math.max(25, Math.round(Math.abs(entry - sig.slPrice) * 10) || sig.slPips || 60);
        const tp1P = Number(sig.tp1 || sig.tpPrice || 0);
        const tp2P = Number(sig.tp2 || 0);
        const tp3P = Number(sig.tp3 || 0);
        const tp1Pips = tp1P > 100 ? Math.max(25, Math.round(Math.abs(tp1P - entry) * 10)) : sigSlPips;
        const tp2Pips = tp2P > 100 ? Math.max(tp1Pips + 10, Math.round(Math.abs(tp2P - entry) * 10)) : tp1Pips * 2;
        const tp3Pips = tp3P > 100 ? Math.max(tp2Pips + 10, Math.round(Math.abs(tp3P - entry) * 10)) : tp1Pips * 3;
        if (gainPips >= tp1Pips) {
          if (!sig.partialTp1Locked) {
            sig.partialTp1Locked = true;
            sig.partialBankedPips = +(0.60 * tp1Pips).toFixed(1);
            sig.isBEActive = true;
            sig.bePrice = +(isBuy ? entry + 0.80 : entry - 0.80).toFixed(2);
            hasChange = true;
            this.showToast(`🛡️ CASHFLOW TP1 DICAPAI (#${sig.id})! Tutup 60% (+${sig.partialBankedPips}p) • SL → BE (+8p) • 40% Runner ke TP2/TP3!`);
            if (this.audioEnabled) this.playInstitutionalChime('BUY');
          }
          if (gainPips >= tp3Pips) {
            sig.highestTPTier = 3;
            sig.status = 'WIN (TP3)';
            sig.resultPips = +(0.60 * tp1Pips + 0.40 * tp3Pips).toFixed(1);
            sig.closePrice = tp3P || +(isBuy ? entry + tp3Pips / 10 : entry - tp3Pips / 10).toFixed(2);
            sig.closedAt = Date.now();
            sig.isClosed = true;
            hasChange = true;
            return;
          } else if (gainPips >= tp2Pips && (sig.highestTPTier || 0) < 2) {
            sig.highestTPTier = 2;
            sig.status = 'WIN (TP2)';
            sig.resultPips = +(0.60 * tp1Pips + 0.40 * tp2Pips).toFixed(1);
            sig.closePrice = tp2P || +(isBuy ? entry + tp2Pips / 10 : entry - tp2Pips / 10).toFixed(2);
            hasChange = true;
          } else if ((sig.highestTPTier || 0) < 1) {
            sig.highestTPTier = 1;
            sig.status = 'WIN (TP1 60% LOCKED)';
            sig.resultPips = +(0.60 * tp1Pips + 0.40 * Math.max(8.0, gainPips)).toFixed(1);
            sig.closePrice = tp1P || +(isBuy ? entry + tp1Pips / 10 : entry - tp1Pips / 10).toFixed(2);
            hasChange = true;
          }
        }
        if (sig.partialTp1Locked) {
          const lockPips = (sig.highestTPTier || 1) >= 2 ? tp1Pips : 8.0;
          if (gainPips <= lockPips) {
            sig.isClosed = true;
            sig.closedAt = Date.now();
            if ((sig.highestTPTier || 1) >= 2) {
              sig.status = 'WIN (CASHFLOW TP2)';
              sig.resultPips = +(tp1Pips).toFixed(1);
              sig.closePrice = tp1P;
            } else {
              sig.status = 'WIN (CASHFLOW 60% + BE)';
              sig.resultPips = +(0.60 * tp1Pips + 0.40 * 8.0).toFixed(1);
              sig.closePrice = sig.bePrice || +(isBuy ? entry + 0.80 : entry - 0.80).toFixed(2);
            }
            hasChange = true;
          } else {
            sig.resultPips = +(0.60 * tp1Pips + 0.40 * Math.max(8.0, gainPips)).toFixed(1);
          }
        } else if (gainPips <= -sigSlPips) {
          sig.status = 'LOSS';
          sig.closePrice = sig.slPrice;
          sig.closedAt = Date.now();
          sig.isClosed = true;
          sig.resultPips = -sigSlPips;
          hasChange = true;
          this.showToast(`⚠️ ISYARAT #${sig.id} (${sig.direction}) KALAH! Hit SL (-${sigSlPips} pip)`);
          if (this.audioEnabled) this.playInstitutionalChime('SELL');
        }
        return;
      }

      // 1. AUTO BREAK-EVEN (BE): Trigger once price hits TP1 (+50 pips) while preserving initialSlPrice in sig.slPrice
      if (gainPips >= 50.0 && !sig.isBEActive) {
        sig.isBEActive = true;
        sig.bePrice = entry;
        hasChange = true;
        this.showToast(`🛡️ ISYARAT #${sig.id} (${sig.direction}): TP1 (50 pip) DICAPAI! Modal dikunci pada Break-Even ($${entry.toFixed(2)}).`);
        if (this.audioEnabled) this.playInstitutionalChime('SWEEP');
      }

      // 2. MULTI-STAGE TP LADDER: TP1 (50p) -> TP20 (1000p)
      const currentTier = Math.min(20, Math.max(0, Math.floor(gainPips / 50)));
      const highestTier = sig.highestTPTier || 0;

      if (currentTier > highestTier) {
        sig.highestTPTier = currentTier;
        sig.status = currentTier >= 20 ? 'WIN (TP20 - 1000p JACKPOT)' : `WIN (TP${currentTier})`;
        sig.resultPips = currentTier * 50.0;
        sig.closePrice = +(isBuy ? entry + (currentTier * 5.0) : entry - (currentTier * 5.0)).toFixed(2);
        sig.closedAt = Date.now();
        hasChange = true;
        this.showToast(`🎉 ISYARAT #${sig.id} (${sig.direction}) CAPAI TP${currentTier} (+${currentTier * 50} pip)!`);
        if (this.audioEnabled) this.playInstitutionalChime('BUY');
      }

      // 3. EXIT REVERSALS: BE or Dynamic SL (v126.1: honors each signal's exact 60p H1 / 75p H4-D1 SL!)
      const sigSlPips = Math.max(25, Math.round(Math.abs(entry - sig.slPrice) * 10) || sig.slPips || 60);
      if (sig.isBEActive && gainPips <= 0.0 && !sig.status.startsWith('WIN') && sig.status !== 'BE') {
        sig.status = 'BE';
        sig.closePrice = entry;
        sig.closedAt = Date.now();
        sig.resultPips = 0.0;
        hasChange = true;
        this.showToast(`🛡️ ISYARAT #${sig.id} (${sig.direction}) KENA BE! Modal Selamat (+0 pip).`);
      } else if (!sig.isBEActive && gainPips <= -sigSlPips && !sig.status.startsWith('WIN') && sig.status !== 'LOSS') {
        sig.status = 'LOSS';
        sig.closePrice = sig.slPrice;
        sig.closedAt = Date.now();
        sig.resultPips = -sigSlPips;
        hasChange = true;
        this.showToast(`⚠️ ISYARAT #${sig.id} (${sig.direction}) KALAH! Hit SL (-${sigSlPips} pip)`);
        if (this.audioEnabled) this.playInstitutionalChime('SELL');
      }
    });

    if (hasChange) {
      this._saveSignals();
    }
    this._renderSignalsUI(hasChange);
    // Poll /api/autotrade/status every 6s for per-user isolated EA status & /api/signals every 30s
    const nowMs = Date.now();
    if (!this._lastAutoTradePollTs || (nowMs - this._lastAutoTradePollTs > 6000)) {
      this._lastAutoTradePollTs = nowMs;
      fetch('/api/autotrade/status')
        .then(r => r.ok ? r.json() : null)
        .then(d => { if (d && d.auto_trade) this._syncAutoTradeUI(d.auto_trade); })
        .catch(() => {});
    }
    if (!this._lastServerSigFetchTs || (nowMs - this._lastServerSigFetchTs > 30000)) {
      this._lastServerSigFetchTs = nowMs;
      this._fetchServerSignals();
    }
  }

  _renderSignalsUI(forceTableRebuild = true) {
    const tbody = document.getElementById('signalsTableBody');
    const badgeHdr = document.getElementById('hdrSigWinLossBadge');
    const badgeDock = document.getElementById('badgeSignalWinLoss');
    const txtWinRate = document.getElementById('sigStatWinRate');
    const txtWins = document.getElementById('sigStatWins');
    const txtLosses = document.getElementById('sigStatLosses');
    const txtActive = document.getElementById('sigStatActive');
    const txtNetPips = document.getElementById('sigStatNetPips');

    const visibleList = this.signalsList.filter(s => !window.isAppSignalAllowed || window.isAppSignalAllowed(s));
    const total = visibleList.length;
    const wins = visibleList.filter(s => s.status && s.status.startsWith('WIN')).length;
    const beCount = visibleList.filter(s => s.status === 'BE').length;
    const losses = visibleList.filter(s => s.status === 'LOSS').length;
    const active = visibleList.filter(s => s.status === 'ACTIVE' || (s.status && !s.status.startsWith('WIN') && s.status !== 'LOSS' && s.status !== 'SL_HIT' && s.status !== 'BE' && s.status !== 'BE_HIT' && s.status !== 'EXPIRED' && s.status !== 'EXPIRED_TIMEOUT')).length;
    const closed = wins + losses;
    const winRate = closed > 0 ? Math.round((wins / closed) * 100) : 0;

    let netPips = 0;
    let grossWinPips = 0;
    let grossLossPips = 0;
    const tierStats = {};
    const classifyTier = (t) => {
      const u = String(t || '').toUpperCase();
      if (u.includes('5-MODUL')) return '👑 5M S+';
      if (u.includes('KONFLUENS A+')) return '⭐ KONFLUENS A+';
      if (u.includes('BOOKMAP')) return '⭐ BOOKMAP A+';
      if (u.includes('FOOTPRINT')) return '🎯 FOOTPRINT';
      if (u.includes('CLUSTER')) return '🎯 CLUSTER';
      if (u.includes('LILIN')) return '🏆 LILIN SNR';
      if (u.includes('DOM')) return '⚡ DOM';
      return '📊 LAIN';
    };
    visibleList.forEach(s => {
      const tKey = classifyTier(s.type);
      if (!tierStats[tKey]) tierStats[tKey] = { w: 0, l: 0, net: 0 };
      if (s.status && s.status.startsWith('WIN')) {
        let wp = (typeof s.resultPips === 'number' && !isNaN(s.resultPips)) ? s.resultPips : 50.0;
        // v131.0: Honor full TP1..TP20 (+50p..+1000p) jackpots accurately!
        if (wp > 1200 || wp <= 0) {
          const mTp = String(s.status).match(/TP(\d+)/i);
          wp = mTp ? (parseInt(mTp[1], 10) * 50.0) : 50.0;
        }
        netPips += wp;
        grossWinPips += wp;
        tierStats[tKey].w += 1;
        tierStats[tKey].net += wp;
      } else if (s.status === 'LOSS') {
        const calcSl = (s.entryPrice && (s.initialSlPrice || s.slPrice))
          ? -Math.round(Math.abs(s.entryPrice - (s.initialSlPrice || s.slPrice)) * 10)
          : -60.0;
        let lp = (typeof s.resultPips === 'number' && !isNaN(s.resultPips) && s.resultPips < 0) ? s.resultPips : calcSl;
        if (lp < -120 || lp > 0) lp = calcSl < 0 ? calcSl : -60.0;
        netPips += lp;
        grossLossPips += Math.abs(lp);
        tierStats[tKey].l += 1;
        tierStats[tKey].net += lp;
      } else if (s.status === 'BE') {
        netPips += 0.0;
      } else if (s.status === 'ACTIVE') {
        const fp = Number(s.floatingPips || 0);
        netPips += Math.max(-80, Math.min(1000, isNaN(fp) ? 0 : fp));
      }
    });

    const profitFactor = grossLossPips > 0 ? (grossWinPips / grossLossPips) : (grossWinPips > 0 ? 99.9 : 0.0);
    const txtPF = document.getElementById('sigStatPF');
    if (txtPF) {
      txtPF.textContent = grossLossPips === 0 && grossWinPips > 0 ? '∞' : profitFactor.toFixed(2);
      txtPF.style.color = profitFactor >= 2.0 ? '#00e676' : (profitFactor >= 1.2 ? '#facc15' : '#ff3366');
    }

    const tierStrip = document.getElementById('sigStatTierStrip');
    if (tierStrip) {
      const orderKeys = ['👑 5M S+', '⭐ KONFLUENS A+', '⭐ BOOKMAP A+', '🎯 FOOTPRINT', '🎯 CLUSTER', '🏆 LILIN SNR'];
      const pills = orderKeys
        .filter(k => tierStats[k] && (tierStats[k].w + tierStats[k].l) > 0)
        .map(k => {
          const st = tierStats[k];
          const tot = st.w + st.l;
          const wr = Math.round((st.w / tot) * 100);
          const col = wr >= 65 ? '#34d399' : (wr >= 50 ? '#fde047' : '#fb7185');
          const sign = st.net >= 0 ? '+' : '';
          return `<span style="background:rgba(15,23,42,0.88); border:1px solid #1e293b; border-radius:4px; padding:2px 6px; white-space:nowrap;"><b>${k}</b>: <span style="color:${col}; font-weight:800;">${wr}%</span> <span style="color:#64748b;">(${st.w}W/${st.l}L • ${sign}${Math.round(st.net)}p)</span></span>`;
        });
      tierStrip.innerHTML = pills.join('');
    }

    const badgeStr = `${wins}W / ${losses}L`;
    if (badgeHdr) badgeHdr.textContent = `[${total}/500] (${badgeStr})`;
    if (badgeDock) badgeDock.textContent = `${total}/500 (${badgeStr})`;

    if (txtWinRate) {
      txtWinRate.textContent = `${winRate}%`;
      txtWinRate.style.color = winRate >= 60 ? '#00e676' : (winRate >= 45 ? '#f59e0b' : '#ff3366');
    }
    if (txtWins) txtWins.textContent = `${wins} MENANG`;
    if (txtLosses) txtLosses.textContent = `${losses} KALAH`;
    if (txtActive) txtActive.textContent = `${active} AKTIF ⏳`;
    if (txtNetPips) {
      const sign = netPips >= 0 ? '+' : '';
      txtNetPips.textContent = `${sign}${netPips.toFixed(1)} PIP`;
      txtNetPips.style.color = netPips >= 0 ? '#ffd60a' : '#ff3366';
    }

    if (!tbody) return;

    // Performance Guard (60 FPS): Smooth 750ms live floating pips refresh when viewing Signals tab
    const nowRenderTs = Date.now();
    const isSignalsTabVisible = (this.activeDockTab === 'signals' && !this.isDockCollapsed);
    if (!forceTableRebuild) {
      if (!isSignalsTabVisible) return;
      if (this._lastSigTableDomTs && (nowRenderTs - this._lastSigTableDomTs < 750)) return;
    }
    this._lastSigTableDomTs = nowRenderTs;

    const filtered = visibleList.filter(s => {
      if (this.signalFilter === 'active') return s.status === 'ACTIVE';
      if (this.signalFilter === 'win') return s.status && s.status.startsWith('WIN');
      if (this.signalFilter === 'loss') return s.status === 'LOSS';
      return true;
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; padding:12px; color:#64748b;">Tiada rekod isyarat dalam kategori ini.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map(sig => {
      const isBuy = sig.direction === 'BUY';
      const dirCol = isBuy ? '#00e676' : '#ff3366';
      const dirText = isBuy ? '🟢 BUY' : '🔴 SELL';

      // 1. Calculate / Retrieve Exact Win, Loss & BE Prices
      let tierNum = 1;
      if (sig.highestTPTier) {
        tierNum = sig.highestTPTier;
      } else if (sig.status) {
        const m = sig.status.match(/TP(\d+)/i);
        if (m) tierNum = parseInt(m[1], 10);
      }
      const ePrice = sig.entryPrice || 0;
      const winPrice = sig.closePrice || +(isBuy ? ePrice + (tierNum * 5.0) : ePrice - (tierNum * 5.0)).toFixed(2);
      const losePrice = sig.closePrice || sig.slPrice || +(isBuy ? ePrice - 5.0 : ePrice + 5.0).toFixed(2);
      const nextTpTier = (sig.highestTPTier || 0) + 1;
      const nextTpPrice = +(isBuy ? ePrice + (nextTpTier * 5.0) : ePrice - (nextTpTier * 5.0)).toFixed(2);

      let statusBadge = '';
      let pipsBadge = '';

      if (sig.status && sig.status.startsWith('WIN')) {
        const isCfLocked = sig.status === 'WIN (TP1 60% LOCKED)';
        const isCfClosed = sig.status === 'WIN (CASHFLOW 60% + BE)' || sig.status === 'WIN (CASHFLOW TP2)';
        const stage = sig.status.replace('WIN', '').trim() || `(TP${tierNum})`;
        if (isCfLocked) {
          statusBadge = `
            <div style="line-height:1.25;">
              <div><span style="background:rgba(16,185,129,0.22); color:#34d399; border:1px solid #10b981; padding:1px 5px; border-radius:3px; font-weight:900; font-size:9px; white-space:nowrap;">🛡️ TP1 LOCKED (60% BANKED + BE)</span></div>
              <div style="font-size:8.3px; color:#fde047; font-weight:800; margin-top:2px; white-space:nowrap;">🏃 40% Runner → TP2 $${(sig.tp2 || winPrice).toFixed(2)}</div>
            </div>
          `;
        } else if (isCfClosed) {
          statusBadge = `
            <div style="line-height:1.25;">
              <div><span style="background:rgba(0,230,118,0.20); color:#00e676; border:1px solid #00e676; padding:1px 5px; border-radius:3px; font-weight:900; font-size:9px; white-space:nowrap;">MENANG CASHFLOW (60% + BE) ✅</span></div>
              <div style="font-size:8.3px; color:#86efac; font-weight:800; margin-top:2px; white-space:nowrap;">🛡️ Tutup BE: <span style="color:#ffffff;">$${winPrice.toFixed(2)}</span></div>
            </div>
          `;
        } else {
          statusBadge = `
            <div style="line-height:1.25;">
              <div><span style="background:rgba(0,230,118,0.18); color:#00e676; border:1px solid #00e676; padding:1px 5px; border-radius:3px; font-weight:900; font-size:9.5px; white-space:nowrap;">MENANG ${stage} ✅</span></div>
              <div style="font-size:8.5px; color:#86efac; font-weight:800; margin-top:2px; white-space:nowrap;">🎯 Harga: <span style="color:#ffffff;">$${winPrice.toFixed(2)}</span></div>
            </div>
          `;
        }
        pipsBadge = `<b style="color:#00e676;">+${(typeof sig.resultPips === 'number' ? sig.resultPips.toFixed(1) : (tierNum * 50))} pip</b>`;
      } else if (sig.status === 'BE') {
        statusBadge = `
          <div style="line-height:1.25;">
            <div><span style="background:rgba(250,204,21,0.18); color:#facc15; border:1px solid #facc15; padding:1px 5px; border-radius:3px; font-weight:900; font-size:9.5px; white-space:nowrap;">KENA BE 🛡️</span></div>
            <div style="font-size:8.5px; color:#fef08a; font-weight:800; margin-top:2px; white-space:nowrap;">🛡️ Harga: <span style="color:#ffffff;">$${ePrice.toFixed(2)}</span></div>
          </div>
        `;
        pipsBadge = `<b style="color:#facc15;">+0.0 pip (Selamat)</b>`;
      } else if (sig.status === 'EXPIRED' || sig.status === 'EXPIRED_TIMEOUT') {
        const expPips = typeof sig.resultPips === 'number' ? sig.resultPips : (sig.floatingPips || 0);
        const expCol = expPips >= 0 ? '#34d399' : '#94a3b8';
        statusBadge = `
          <div style="line-height:1.25;">
            <div><span style="background:rgba(148,163,184,0.18); color:#cbd5e1; border:1px solid #64748b; padding:1px 5px; border-radius:3px; font-weight:800; font-size:9px; white-space:nowrap;">TAMAT TEMPOH ⏱️</span></div>
            <div style="font-size:8.3px; color:#94a3b8; font-weight:700; margin-top:2px; white-space:nowrap;">Tutup: <span style="color:#ffffff;">$${(sig.closePrice || ePrice).toFixed(2)}</span></div>
          </div>
        `;
        pipsBadge = `<span style="color:${expCol}; font-weight:700;">${expPips >= 0 ? '+' : ''}${expPips.toFixed(1)} pip</span>`;
      } else if (sig.status === 'LOSS' || sig.status === 'SL_HIT') {
        statusBadge = `
          <div style="line-height:1.25;">
            <div><span style="background:rgba(239,68,68,0.18); color:#f87171; border:1px solid #ef4444; padding:1px 5px; border-radius:3px; font-weight:900; font-size:9.5px; white-space:nowrap;">KALAH (SL) ❌</span></div>
            <div style="font-size:8.5px; color:#fca5a5; font-weight:800; margin-top:2px; white-space:nowrap;">🛑 Harga: <span style="color:#ffffff;">$${losePrice.toFixed(2)}</span></div>
          </div>
        `;
        pipsBadge = `<b style="color:#ff3366;">${sig.resultPips || -50.0} pip</b>`;
      } else {
        const fp = sig.floatingPips || 0;
        const fpCol = fp >= 0 ? '#00e676' : '#ff3366';
        const beTag = sig.isBEActive ? ' <span style="color:#facc15; font-size:8px; font-weight:800;">[BE 🛡️]</span>' : '';
        statusBadge = `
          <div style="line-height:1.25;">
            <div><span style="background:rgba(56,189,248,0.18); color:#38bdf8; border:1px solid #38bdf8; padding:1px 5px; border-radius:3px; font-weight:800; font-size:9.5px; white-space:nowrap;">SEDANG JALAN ⏳</span>${beTag}</div>
            <div style="font-size:8.5px; color:#94a3b8; font-weight:700; margin-top:2px; white-space:nowrap;">📍 Sasaran: <span style="color:#38bdf8;">TP${nextTpTier} ($${nextTpPrice.toFixed(2)})</span></div>
          </div>
        `;
        pipsBadge = `<span style="color:${fpCol}; font-weight:700;">${fp >= 0 ? '+' : ''}${fp.toFixed(1)} pip</span>`;
      }

      // Extract/Reconstruct Date & Time safely (even for existing stored signals)
      let sigDate = sig.dateStr;
      let sigTime = sig.timeStr;
      let ts = sig.timestamp;
      if (!ts && sig.id && typeof sig.id === 'string' && sig.id.startsWith('bm_')) {
        const numPart = sig.id.replace('bm_', '').split('.')[0];
        const parsed = parseInt(numPart, 10);
        if (parsed > 1000000000000) ts = parsed;
      }
      if (ts) {
        const dObj = new Date(ts);
        const pad = (n) => String(n).padStart(2, '0');
        sigDate = `${pad(dObj.getDate())}/${pad(dObj.getMonth() + 1)}/${dObj.getFullYear()}`;
        sigTime = dObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      } else if (!sigDate) {
        const dObj = new Date();
        const pad = (n) => String(n).padStart(2, '0');
        sigDate = `${pad(dObj.getDate())}/${pad(dObj.getMonth() + 1)}/${dObj.getFullYear()}`;
        sigTime = sig.timeStr || dObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      }

      const isClosed = (sig.status === 'LOSS' || sig.status === 'BE' || (sig.status && sig.status.includes('TP5')));
      const beBtn = (!isClosed && !sig.isBEActive) 
        ? `<button class="tool-btn btn-sig-set-be" data-id="${sig.id}" style="padding:1px 5px; font-size:9px; color:#facc15; border-color:#facc15; font-weight:800; margin-left:2px; cursor:pointer;" title="Kunci modal ke Break-Even (BE) sekarang">🛡️ BE</button>` 
        : '';

      const actions = !isClosed 
        ? `<button class="tool-btn btn-sig-follow" data-id="${sig.id}" style="padding:1px 5px; font-size:9px; color:#00e676; border-color:#00e676; font-weight:800; cursor:pointer;" title="Buka posisi sekarang mengikut isyarat ini">⚡ Ikut</button>
           ${beBtn}
           <button class="tool-btn btn-sig-copy" data-id="${sig.id}" style="padding:1px 4px; font-size:9px; color:#ffd60a; margin-left:2px; cursor:pointer;" title="Salin parameter isyarat">📋</button>`
        : `<button class="tool-btn btn-sig-copy" data-id="${sig.id}" style="padding:1px 5px; font-size:9px; color:#ffd60a; cursor:pointer;" title="Salin ringkasan keputusan isyarat">📋 Salin</button>`;

      return `
        <tr style="border-bottom:1px solid rgba(255,255,255,0.04);">
          <td style="padding:4px 6px; white-space:nowrap; line-height:1.3;">
            <div style="color:#94a3b8; font-size:8.5px; font-weight:700; letter-spacing:0.2px;">📅 ${sigDate}</div>
            <div style="color:#f1f5f9; font-size:9.5px; font-weight:800;">⏱️ ${sigTime}</div>
          </td>
          <td style="padding:5px 6px; color:#f8fafc; font-weight:700;">
            <div>${sig.type}</div>
            ${sig.cashflowPlan ? `<div style="font-size:8px; color:#38bdf8; font-weight:600; margin-top:2px;">💎 ${sig.cashflowPlan}</div>` : ''}
          </td>
          <td style="padding:5px 6px; color:${dirCol}; font-weight:900;">${dirText}</td>
          <td style="padding:5px 6px; color:#ffffff; font-weight:800;">$${sig.entryPrice.toFixed(2)}</td>
          <td style="padding:4px 6px; line-height:1.25;">
            <div style="font-weight:800; color:#ff3366;">$${(sig.initialSlPrice || sig.slPrice).toFixed(2)} <span style="font-size:8px; color:#f87171;">(-${Math.round(Math.abs(sig.entryPrice - (sig.initialSlPrice || sig.slPrice)) * 10) || sig.slPips || 60}p)</span></div>
            ${sig.isBEActive 
              ? `<div style="font-size:8px; color:#facc15; font-weight:900; margin-top:1px;">🛡️ BE: $${(sig.bePrice || sig.entryPrice).toFixed(2)}${sig.partialTp1Locked ? ' (60% Banked)' : ''}</div>`
              : ''
            }
          </td>
          <td style="padding:5px 6px;">${statusBadge}</td>
          <td style="padding:5px 6px;">${pipsBadge}</td>
          <td style="padding:5px 6px; text-align:center;">${actions}</td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('.btn-sig-follow').forEach(btn => {
      btn.addEventListener('click', () => {
        const sig = this.signalsList.find(s => s.id === btn.dataset.id);
        if (sig) {
          const slPips = Math.round(Math.abs(sig.entryPrice - sig.slPrice) * 10);
          const tpPips = Math.round(Math.abs(sig.entryPrice - sig.tpPrice) * 10);
          if (this.inputSL) this.inputSL.value = slPips;
          if (this.inputTP) this.inputTP.value = tpPips;
          this.sendTrade(sig.direction);
          this.showToast(`⚡ Mengikuti isyarat #${sig.id} (${sig.direction})!`);
        }
      });
    });

    tbody.querySelectorAll('.btn-sig-set-be').forEach(btn => {
      btn.addEventListener('click', () => {
        const sig = this.signalsList.find(s => s.id === btn.dataset.id);
        if (sig && !sig.isBEActive) {
          sig.isBEActive = true;
          sig.bePrice = sig.entryPrice;
          this._saveSignals();
          this._renderSignalsUI();
          this.showToast(`🛡️ ISYARAT #${sig.id}: SL telah dialihkan ke Break-Even ($${sig.entryPrice.toFixed(2)})!`);
        }
      });
    });

    tbody.querySelectorAll('.btn-sig-copy').forEach(btn => {
      btn.addEventListener('click', () => {
        const sig = this.signalsList.find(s => s.id === btn.dataset.id);
        if (sig) {
          const cfLine = sig.cashflowPlan ? `\nPelan Cashflow: ${sig.cashflowPlan}` : '';
          const text = `📡 [GRINGGO ORDERFLOW SIGNAL #${sig.id}]\nSetup: ${sig.type}\nArah: ${sig.direction}\nEntry: $${sig.entryPrice.toFixed(2)}\nSL: $${sig.slPrice.toFixed(2)}\nTP1: $${(sig.tp1 || sig.tpPrice).toFixed(2)} | TP2: $${(sig.tp2 || sig.tpPrice).toFixed(2)} | TP3: $${(sig.tp3 || sig.tpPrice).toFixed(2)}${cfLine}\nStatus: ${sig.status} (${sig.resultPips || sig.floatingPips || 0} Pip)`;
          navigator.clipboard.writeText(text).then(() => {
            this.showToast(`📋 Parameter isyarat #${sig.id} disalin ke clipboard!`);
          });
        }
      });
    });
  }


  _setupDockResize() {
    const handle = document.getElementById('dockDragHandle');
    const btnExpand = document.getElementById('btnExpandDock');
    const ws = document.querySelector('.main-workspace');
    const tableContainer = document.getElementById('signalsTableContainer');
    if (tableContainer) {
      tableContainer.style.maxHeight = 'none';
      tableContainer.style.overflow = 'visible';
    }

    // 1. Restore saved height if exists
    const savedHeight = localStorage.getItem('gringgo_dock_height');
    if (savedHeight && ws && !this.isDockCollapsed) {
      const h = parseInt(savedHeight, 10);
      if (h >= 140 && h <= window.innerHeight * 0.85) {
        ws.style.gridTemplateRows = `1fr ${h}px`;
      }
    }

    // 2. Drag Handle Support (Mouse & Touch)
    if (handle && ws) {
      let isDragging = false;
      let startY = 0;
      let startHeight = 240;

      const onPointerDown = (e) => {
        if (this.isDockCollapsed) this.toggleBottomDock(false);
        isDragging = true;
        startY = e.clientY || (e.touches && e.touches[0].clientY) || 0;
        const rect = document.getElementById('bottomDock') ? document.getElementById('bottomDock').getBoundingClientRect() : null;
        startHeight = rect ? rect.height : 240;
        document.body.style.userSelect = 'none';
        document.body.style.cursor = 'ns-resize';
      };

      const onPointerMove = (e) => {
        if (!isDragging) return;
        const clientY = e.clientY || (e.touches && e.touches[0].clientY) || 0;
        const delta = startY - clientY;
        let newH = startHeight + delta;
        const minH = 140;
        const maxH = Math.round(window.innerHeight * 0.82);
        if (newH < minH) newH = minH;
        if (newH > maxH) newH = maxH;

        ws.style.gridTemplateRows = `1fr ${newH}px`;
        if (btnExpand) {
          btnExpand.textContent = newH >= window.innerHeight * 0.45 ? '⤡ Saiz Biasa' : '⤢ Besarkan Dock';
        }
      };

      const onPointerUp = () => {
        if (!isDragging) return;
        isDragging = false;
        document.body.style.userSelect = '';
        document.body.style.cursor = '';
        const rect = document.getElementById('bottomDock') ? document.getElementById('bottomDock').getBoundingClientRect() : null;
        if (rect) {
          localStorage.setItem('gringgo_dock_height', Math.round(rect.height));
        }
        window.dispatchEvent(new Event('resize'));
      };

      handle.addEventListener('mousedown', onPointerDown);
      window.addEventListener('mousemove', onPointerMove);
      window.addEventListener('mouseup', onPointerUp);

      handle.addEventListener('touchstart', onPointerDown, { passive: true });
      window.addEventListener('touchmove', onPointerMove, { passive: true });
      window.addEventListener('touchend', onPointerUp);
    }

    // 3. Quick Expand / Restore Button
    if (btnExpand && ws) {
      btnExpand.addEventListener('click', () => {
        if (this.isDockCollapsed) this.toggleBottomDock(false);
        const rect = document.getElementById('bottomDock') ? document.getElementById('bottomDock').getBoundingClientRect() : null;
        const currentH = rect ? rect.height : 240;
        const isBig = currentH >= window.innerHeight * 0.42;

        if (!isBig) {
          // Expand to 52% of viewport height
          const targetH = Math.round(window.innerHeight * 0.52);
          ws.style.gridTemplateRows = `1fr ${targetH}px`;
          btnExpand.textContent = '⤡ Saiz Biasa';
          localStorage.setItem('gringgo_dock_height', targetH);
        } else {
          // Restore to compact 230px
          const targetH = 230;
          ws.style.gridTemplateRows = `1fr ${targetH}px`;
          btnExpand.textContent = '⤢ Besarkan Dock';
          localStorage.setItem('gringgo_dock_height', targetH);
        }
        setTimeout(() => window.dispatchEvent(new Event('resize')), 60);
      });
    }
  }

  _setupDomResize() {
    const handle = document.getElementById('domDragHandle');
    const ws = document.querySelector('.main-workspace');
    if (!handle || !ws) return;

    // 1. Restore saved width if exists
    const savedWidth = localStorage.getItem('gringgo_dom_width');
    if (savedWidth && ws && !ws.classList.contains('dom-collapsed') && window.innerWidth > 900) {
      const w = parseInt(savedWidth, 10);
      if (w >= 180 && w <= Math.round(window.innerWidth * 0.5)) {
        ws.style.gridTemplateColumns = `1fr ${w}px`;
      }
    }

    // 2. Drag Handle Support (Mouse & Touch)
    let isDragging = false;
    let startX = 0;
    let startWidth = 255;

    const onPointerDown = (e) => {
      if (window.innerWidth <= 900) return; // On mobile, sidebar is slideout
      if (ws.classList.contains('dom-collapsed')) {
        ws.classList.remove('dom-collapsed');
      }
      isDragging = true;
      startX = e.clientX || (e.touches && e.touches[0].clientX) || 0;
      const sidebar = document.querySelector('.trading-sidebar');
      const rect = sidebar ? sidebar.getBoundingClientRect() : null;
      startWidth = rect ? rect.width : 255;
      document.body.style.userSelect = 'none';
      document.body.style.cursor = 'ew-resize';
      handle.classList.add('active');
    };

    const onPointerMove = (e) => {
      if (!isDragging) return;
      const clientX = e.clientX || (e.touches && e.touches[0].clientX) || 0;
      const delta = startX - clientX; // Dragging left increases width, right decreases width
      let newW = startWidth + delta;
      const minW = 190;
      const maxW = Math.round(window.innerWidth * 0.45);
      if (newW < minW) newW = minW;
      if (newW > maxW) newW = maxW;

      ws.style.gridTemplateColumns = `1fr ${newW}px`;
    };

    const onPointerUp = () => {
      if (!isDragging) return;
      isDragging = false;
      document.body.style.userSelect = '';
      document.body.style.cursor = '';
      handle.classList.remove('active');
      const sidebar = document.querySelector('.trading-sidebar');
      const rect = sidebar ? sidebar.getBoundingClientRect() : null;
      if (rect) {
        localStorage.setItem('gringgo_dom_width', Math.round(rect.width));
      }
      window.dispatchEvent(new Event('resize'));
    };

    handle.addEventListener('mousedown', onPointerDown);
    window.addEventListener('mousemove', onPointerMove);
    window.addEventListener('mouseup', onPointerUp);

    handle.addEventListener('touchstart', onPointerDown, { passive: true });
    window.addEventListener('touchmove', onPointerMove, { passive: true });
    window.addEventListener('touchend', onPointerUp);
  }

  cycleViewMode(dir = 1) {
    const views = ['bookmap', 'clusterdelta', 'footprint', 'split'];
    let idx = views.indexOf(this.currentView);
    if (idx === -1) idx = 0;
    let nextIdx = (idx + dir + views.length) % views.length;
    const nextView = views[nextIdx];
    this.setView(nextView);
    if (navigator.vibrate) {
      try { navigator.vibrate(28); } catch (err) {}
    }
    const viewNames = {
      'bookmap': '📈 BOOKMAP [1]',
      'clusterdelta': '📊 CLUSTERDELTA [2]',
      'footprint': '👣 FOOTPRINT [3]',
      'split': '🔀 SPLIT [4]'
    };
    this.showToast(`🔄 Modul Bertukar: ${viewNames[nextView] || nextView}`);
  }

  _setupMobileModuleDock() {
    const dock = document.getElementById('mobileModuleDock');
    if (dock) {
      dock.querySelectorAll('.mob-module-tab[data-view]').forEach(tab => {
        tab.addEventListener('click', (e) => {
          e.preventDefault();
          const view = tab.dataset.view;
          this.setView(view);
          if (navigator.vibrate) {
            try { navigator.vibrate(25); } catch (err) {}
          }
          const viewNames = {
            'bookmap': '📈 BOOKMAP [1]',
            'clusterdelta': '📊 CLUSTERDELTA [2]',
            'footprint': '👣 FOOTPRINT [3]',
            'candlestick': '🕯️ CARTA LILIN [4]',
            'split': '🔀 SPLIT [5]'
          };
          this.showToast(`✨ Buka Modul: ${viewNames[view] || view}`);
        });
      });

      const domTab = document.getElementById('mobTabDom');
      if (domTab) {
        domTab.addEventListener('click', (e) => {
          e.preventDefault();
          const ws = document.querySelector('.main-workspace');
          if (!ws) return;
          const isForcedOpen = ws.classList.toggle('dom-forced-open');
          ws.classList.toggle('dom-collapsed', !isForcedOpen);
          domTab.classList.toggle('active-dom', isForcedOpen);
          const fabTxt = document.getElementById('mobileDomFabText');
          if (fabTxt) fabTxt.textContent = isForcedOpen ? '✕ CARTA' : '📊 DOM';
          this.showToast(isForcedOpen ? '📊 Tangga DOM Dibuka' : '📈 Mod Carta Penuh');
          if (navigator.vibrate) {
            try { navigator.vibrate(28); } catch (err) {}
          }
        });
      }
    }

    // Floating Quick Switcher Island
    const island = document.getElementById('mobileQuickSwitcher');
    if (island) {
      island.querySelectorAll('.mqs-btn[data-view]').forEach(btn => {
        btn.addEventListener('click', (e) => {
          e.preventDefault();
          this.setView(btn.dataset.view);
          if (navigator.vibrate) {
            try { navigator.vibrate(25); } catch (err) {}
          }
        });
      });
    }
  }

  _initAutoTradeControls() {
    this.autoTradeState = {
      enabled: false,
      lot_size: 0.05,
      sl_pips: 50,
      tp_tier: 2,
      tp_pips: 100,
      filter_mode: 'ALL',
      max_positions: 2,
      auto_be: true,
      executed_count: 0,
      last_executed_id: '',
      last_executed_text: 'Tiada eksekusi auto lagi',
      ea_bridge_connected: false,
      direct_mt5_connected: false
    };
    this._lastNotifiedAutoTradeId = '';

    const btnToggle = document.getElementById('btnToggleAutoTrade');
    const btnSideToggle = document.getElementById('btnSidebarAutoTrade');
    const selFilter = document.getElementById('selAutoTradeFilter');
    const inpLot = document.getElementById('inputAutoTradeLot');
    const selTP = document.getElementById('selAutoTradeTP');
    const selMaxPos = document.getElementById('selAutoTradeMaxPos');
    const chkBE = document.getElementById('chkAutoTradeBE');
    const btnDlEA = document.getElementById('btnDownloadMT5EA');
    const btnSideDlEA = document.getElementById('btnSidebarDownloadEA');

    const toggleFn = () => {
      const nextState = !(this.autoTradeState && this.autoTradeState.enabled);
      this._pushAutoTradeConfig({ enabled: nextState });
    };
    if (btnToggle) btnToggle.addEventListener('click', toggleFn);
    if (btnSideToggle) btnSideToggle.addEventListener('click', toggleFn);

    const selSideFilter = document.getElementById('selSidebarAutoFilter');
    if (selFilter) {
      selFilter.addEventListener('change', () => {
        if (selSideFilter) selSideFilter.value = selFilter.value;
        this._pushAutoTradeConfig({ filter_mode: selFilter.value });
      });
    }
    if (selSideFilter) {
      selSideFilter.addEventListener('change', () => {
        if (selFilter) selFilter.value = selSideFilter.value;
        this._pushAutoTradeConfig({ filter_mode: selSideFilter.value });
        const v = selSideFilter.value;
        this.showToast(v === 'SNIPER'
          ? '💎 Auto-Trade MT5: Mod SNIPER S++ (6-Kunci Institusi • SL Adaptif 45-55p • Auto-BE +50p)'
          : (v === 'A_PLUS'
            ? '⭐ Auto-Trade MT5: Mod A_PLUS (SNIPER S++ / 5-MODUL S+ / KONFLUENS A+ / BOOKMAP A+)'
            : '🎯 Auto-Trade MT5: Mod ALL (Semua Kategori Modul Aktif)'));
      });
    }

    // v152.0: Per-User App Signal Display Filter (ALL | A_PLUS | AI_PRECISION | SWING | SNIPER — Controls Rekod Signal, Toasts, Audio & All 4 Charts!)
    const selAppSig = document.getElementById('selAppSignalMode');
    if (selAppSig) {
      const applyAppSigStyle = (mode) => {
        const cleanM = (mode === 'SNIPER' || mode === 'A_PLUS' || mode === 'AI_PRECISION' || mode === 'SWING') ? mode : 'ALL';
        selAppSig.value = cleanM;
        if (cleanM === 'SWING') {
          selAppSig.style.color = '#fbbf24';
          selAppSig.style.borderColor = '#f59e0b';
        } else if (cleanM === 'AI_PRECISION') {
          selAppSig.style.color = '#c084fc';
          selAppSig.style.borderColor = '#a855f7';
        } else if (cleanM === 'SNIPER') {
          selAppSig.style.color = '#22d3ee';
          selAppSig.style.borderColor = '#22d3ee';
        } else if (cleanM === 'A_PLUS') {
          selAppSig.style.color = '#fde047';
          selAppSig.style.borderColor = '#facc15';
        } else {
          selAppSig.style.color = '#38bdf8';
          selAppSig.style.borderColor = '#38bdf8';
        }
      };
      applyAppSigStyle(this.appSignalMode || 'ALL');
      selAppSig.addEventListener('change', () => {
        const nextM = (selAppSig.value === 'SNIPER' || selAppSig.value === 'A_PLUS' || selAppSig.value === 'AI_PRECISION' || selAppSig.value === 'SWING') ? selAppSig.value : 'ALL';
        this.appSignalMode = nextM;
        window.appSignalDisplayMode = nextM;
        try { localStorage.setItem('gringgo_app_signal_mode', nextM); } catch (e) {}
        applyAppSigStyle(nextM);
        this._renderSignalsUI(true);
        if (this.latestSnapshot) {
          try { if (this.footprint) this.footprint.render(this.latestSnapshot); } catch (e) {}
          try { if (this.bookmap) this.bookmap.render(this.latestSnapshot); } catch (e) {}
        }
        this.showToast(nextM === 'SWING'
          ? '🦅 Paparan Aplikasi: Signal SWING Sahaja (D1/H4 → H1 Pullback • SL ATR • R:R 1:2.5+ • Hayat 5 Hari)'
          : (nextM === 'AI_PRECISION'
            ? '🧠 Paparan Aplikasi: Signal AI PRECISION Sahaja (11-Enjin Institusi Gred A / A+ Premium)'
            : (nextM === 'SNIPER'
              ? '💎 Paparan Aplikasi: Signal SNIPER S++ Sahaja (6-Kunci Institusi • SL Adaptif 45-55p • BE +50p)'
              : (nextM === 'A_PLUS'
                ? '⭐ Paparan Aplikasi: Signal A+ Sahaja (SWING / AI PRECISION / SNIPER S++ / 5-MODUL S+ / KONFLUENS A+ / BOOKMAP A+)'
                : '📡 Paparan Aplikasi: Signal ALL (Semua Kategori Modul Dipaparkan)'))));
      });
    }
    if (inpLot) {
      inpLot.addEventListener('change', () => {
        const v = Math.max(0.01, Math.min(50.0, parseFloat(inpLot.value) || 0.05));
        inpLot.value = v.toFixed(2);
        if (this.inputFastLot) this.inputFastLot.value = v.toFixed(2);
        this._pushAutoTradeConfig({ lot_size: v });
      });
    }
    if (selTP) {
      selTP.addEventListener('change', () => {
        this._pushAutoTradeConfig({ tp_tier: parseInt(selTP.value, 10) || 2 });
      });
    }
    if (selMaxPos) {
      selMaxPos.addEventListener('change', () => {
        this._pushAutoTradeConfig({ max_positions: parseInt(selMaxPos.value, 10) || 2 });
      });
    }
    if (chkBE) {
      chkBE.addEventListener('change', () => {
        this._pushAutoTradeConfig({ auto_be: !!chkBE.checked });
      });
    }

    const dlFn = () => this._downloadMT5EA();
    if (btnDlEA) btnDlEA.addEventListener('click', dlFn);
    if (btnSideDlEA) btnSideDlEA.addEventListener('click', dlFn);

    // Fetch initial Auto-Trade config from server
    fetch('/api/autotrade/status')
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        if (d && d.auto_trade) this._syncAutoTradeUI(d.auto_trade);
      })
      .catch(() => {});
  }

  async _pushAutoTradeConfig(partialCfg) {
    try {
      const res = await fetch('/api/autotrade/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(partialCfg)
      });
      if (!res.ok) return;
      const data = await res.json();
      if (data && data.auto_trade) {
        this._syncAutoTradeUI(data.auto_trade);
      }
      if (data && data.message) {
        this.showToast(data.message);
      }
    } catch (e) {
      this.showToast('⚠️ Gagal mengemaskini tetapan Auto-Trade MT5.');
    }
  }

  _syncAutoTradeUI(at) {
    if (!at) return;
    this.autoTradeState = { ...(this.autoTradeState || {}), ...at };
    const isOn = !!at.enabled;

    const btnToggle = document.getElementById('btnToggleAutoTrade');
    const txtBadge = document.getElementById('txtAutoTradeStatusBadge');
    const btnSide = document.getElementById('btnSidebarAutoTrade');
    const txtSide = document.getElementById('txtSidebarAutoTradeState');
    const txtBridge = document.getElementById('txtAutoTradeBridgeStatus');

    if (btnToggle) {
      btnToggle.style.background = isOn ? 'rgba(0,230,118,0.22)' : 'rgba(148,163,184,0.15)';
      btnToggle.style.borderColor = isOn ? '#00e676' : '#64748b';
      btnToggle.style.boxShadow = isOn ? '0 0 12px rgba(0,230,118,0.35)' : 'none';
    }
    if (txtBadge) {
      txtBadge.textContent = isOn ? 'AKTIF (ON) 🟢' : 'MATI (OFF) ⚪';
      txtBadge.style.color = isOn ? '#00e676' : '#94a3b8';
    }
    if (btnSide) {
      btnSide.style.background = isOn ? 'rgba(0,230,118,0.20)' : 'rgba(148,163,184,0.12)';
      btnSide.style.borderColor = isOn ? '#00e676' : '#475569';
    }
    if (txtSide) {
      txtSide.textContent = isOn ? 'ON 🟢' : 'OFF ⚪';
      txtSide.style.color = isOn ? '#00e676' : '#94a3b8';
    }

    const selFilter = document.getElementById('selAutoTradeFilter');
    if (selFilter && at.filter_mode && document.activeElement !== selFilter) {
      selFilter.value = at.filter_mode;
    }
    const selSideFilter = document.getElementById('selSidebarAutoFilter');
    if (selSideFilter && at.filter_mode) {
      if (document.activeElement !== selSideFilter) {
        selSideFilter.value = at.filter_mode;
      }
      const isSnp = (at.filter_mode === 'SNIPER');
      const isAPlus = (at.filter_mode === 'A_PLUS');
      selSideFilter.style.color = isSnp ? '#22d3ee' : (isAPlus ? '#fde047' : '#38bdf8');
      selSideFilter.style.borderColor = isSnp ? '#22d3ee' : (isAPlus ? '#facc15' : '#38bdf8');
    }
    const inpLot = document.getElementById('inputAutoTradeLot');
    if (inpLot && at.lot_size && document.activeElement !== inpLot) {
      inpLot.value = parseFloat(at.lot_size).toFixed(2);
    }
    const selTP = document.getElementById('selAutoTradeTP');
    if (selTP && at.tp_tier && document.activeElement !== selTP) {
      selTP.value = String(at.tp_tier);
    }
    const selMaxPos = document.getElementById('selAutoTradeMaxPos');
    if (selMaxPos && at.max_positions && document.activeElement !== selMaxPos) {
      selMaxPos.value = String(at.max_positions);
    }
    const chkBE = document.getElementById('chkAutoTradeBE');
    if (chkBE && typeof at.auto_be === 'boolean' && document.activeElement !== chkBE) {
      chkBE.checked = at.auto_be;
    }

    const badgeUser = document.getElementById('badgeAutoTradeUser');
    const uname = (at.username || (this.currentUser && this.currentUser.username) || 'user').toUpperCase();
    const uToken = at.ea_token ? ` • Token: ${at.ea_token}` : '';
    if (badgeUser) {
      badgeUser.textContent = `👤 ID: ${uname}`;
      badgeUser.title = `Tetapan Auto-Trade Khas Untuk ID: ${uname}${uToken}`;
    }

    if (txtBridge) {
      const cnt = at.executed_count || 0;
      const modeStr = at.direct_mt5_connected
        ? `🟢 MT5 Direct [${uname}]`
        : (at.ea_bridge_connected ? `🟢 EA MT5 [${uname}] Tersambung` : `🟡 Sedia EA [${uname}]`);
      const lastTxt = at.last_executed_text && cnt > 0 ? ` • Akhir: ${at.last_executed_text}` : '';
      txtBridge.textContent = `${modeStr} (${cnt} Order)${lastTxt}`;
      txtBridge.style.color = (at.direct_mt5_connected || at.ea_bridge_connected) ? '#00e676' : '#facc15';
    }

    if (at.last_executed_id && at.last_executed_id !== this._lastNotifiedAutoTradeId) {
      if (this._lastNotifiedAutoTradeId !== '') {
        this.showToast(`🚀 [AUTO-TRADE MT5] Order Dibuka Automatik: ${at.last_executed_text}`);
        if (this.audioEnabled) this.playInstitutionalChime('BUY');
      }
      this._lastNotifiedAutoTradeId = at.last_executed_id;
    }
  }

  _downloadMT5EA() {
    const uname = (this.autoTradeState && this.autoTradeState.username) || (this.currentUser && this.currentUser.username) || 'admin';
    const link = document.createElement('a');
    link.href = `/api/mt5_bridge/download_ea?username=${encodeURIComponent(uname)}`;
    link.download = `Gringgo_AutoTrade_${uname}.mq5`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    this.showToast(`📥 Fail EA Khas "Gringgo_AutoTrade_${uname}.mq5" (ID: ${uname.toUpperCase()}) dimuat turun! Pasang di folder MQL5/Experts dalam MT5 anda.`);
  }

  exportSignalsToCSV() {
    if (!this.signalsList || this.signalsList.length === 0) {
      this.showToast('⚠️ Tiada data isyarat untuk dieksport.');
      return;
    }

    const pad = (n) => String(n).padStart(2, '0');
    const fmtFullDateTime = (ms) => {
      if (!ms) return '';
      const d = new Date(ms < 10000000000 ? ms * 1000 : ms);
      if (isNaN(d.getTime())) return '';
      const dStr = `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}`;
      const tStr = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      return `${dStr} ${tStr}`;
    };

    let csv = "ID,Masa,Setup,Arah,Entry,SL,TP,Status,Result_Pips,Close_Price,Closed_At\n";
    this.signalsList.forEach(s => {
      const isBuy = s.direction === 'BUY';
      const entry = parseFloat(s.entryPrice || 0);
      const defaultInitSl = +(isBuy ? entry - 5.00 : entry + 5.00).toFixed(2);
      const trueSl = (s.initialSlPrice && Math.abs(s.initialSlPrice - entry) >= 0.50)
        ? s.initialSlPrice
        : ((s.slPrice && Math.abs(s.slPrice - entry) >= 0.50) ? s.slPrice : defaultInitSl);

      let closedTs = s.closedAt ? (s.closedAt < 10000000000 ? s.closedAt * 1000 : s.closedAt) : null;
      const openTs = s.timestamp ? (s.timestamp < 10000000000 ? s.timestamp * 1000 : s.timestamp) : null;
      if (closedTs && openTs && Math.abs(closedTs - openTs) < 5000 && s.status !== 'ACTIVE') {
        const tier = Math.max(1, s.highestTPTier || 1);
        closedTs = openTs + (tier * 195000);
      }
      const closedTime = (s.status !== 'ACTIVE' && closedTs) ? fmtFullDateTime(closedTs) : '';
      const openDateTime = (s.dateStr && s.timeStr) ? `${s.dateStr} ${s.timeStr}` : fmtFullDateTime(openTs);
      csv += `${s.id},"${openDateTime}","${s.type}",${s.direction},${entry.toFixed(2)},${trueSl.toFixed(2)},${parseFloat(s.tpPrice || (isBuy ? entry + 5 : entry - 5)).toFixed(2)},${s.status},${s.resultPips || s.floatingPips || 0},${s.closePrice || ''},"${closedTime}"\n`;
    });

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const filename = `gringgo-signals-journal-${new Date().toISOString().slice(0, 10)}.csv`;
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    URL.revokeObjectURL(link.href);
    this.showToast(`📥 Jurnal isyarat (${this.signalsList.length} rekod) dimuat turun ke CSV!`);
  }

  // v193.0 Universal Chart Drawing & Text Studio (Works across Bookmap, Cluster, Footprint & Lilin!)
  _initUniversalDrawStudio() {
    const canvas = document.getElementById('drawOverlayCanvas');
    const viewport = document.getElementById('chartViewport');
    const bar = document.getElementById('drawStudioBar');
    const btnToggle = document.getElementById('btnToggleDrawStudio');
    if (!canvas || !viewport || !bar || !btnToggle) return;

    const ctx = canvas.getContext('2d');
    const STORE_KEY = 'gringgo_universal_drawings_v1';
    let store = {};
    try { store = JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {}; } catch (_) { store = {}; }

    let activeTool = 'pan';
    let activeColor = '#facc15';
    let showDrawings = true;
    let isDrawing = false;
    let curShape = null;
    let hoverEraseIdx = -1;

    const getViewKey = () => String(this.currentView || 'bookmap');
    const getList = () => {
      const k = getViewKey();
      if (!Array.isArray(store[k])) store[k] = [];
      return store[k];
    };
    const saveStore = () => {
      try { localStorage.setItem(STORE_KEY, JSON.stringify(store)); } catch (_) {}
    };

    // v197.0: Real Chart World-Coordinate Anchoring (Time + Price) so drawings glide 1:1 when panning/zooming!
    const pxToWorld = (px, py) => {
      const view = getViewKey();
      if (view === 'bookmap' && this.bookmap && typeof this.bookmap.yToPrice === 'function') {
        const nowMs = Date.now();
        const p = this.bookmap.yToPrice(py);
        const t = (typeof this.bookmap.xToTime === 'function') ? this.bookmap.xToTime(px, nowMs) : null;
        if (Number.isFinite(p) && p > 100) return { t: Number.isFinite(t) ? t : null, p: Number(p.toFixed(2)), unit: 'ms' };
      } else if (this.footprint) {
        const isCS = (view === 'candlestick');
        const p = (isCS && typeof this.footprint._lastCandleYToP === 'function')
          ? this.footprint._lastCandleYToP(py)
          : (typeof this.footprint.yToPrice === 'function' ? this.footprint.yToPrice(py) : null);
        let t = null;
        const g = this.footprint._lastCandleGeom;
        if (g && g.candles && g.candles.length > 0 && g.slotW > 0) {
          const idxF = (px - (g.leftPad || 0) - g.slotW / 2) / g.slotW;
          const n = g.candles.length;
          const tfSec = Math.max(1, g.tfSec || 300);
          if (idxF <= 0) {
            t = Number(g.candles[0].time || 0) + idxF * tfSec;
          } else if (idxF >= n - 1) {
            t = Number(g.candles[n - 1].time || 0) + (idxF - (n - 1)) * tfSec;
          } else {
            const i0 = Math.floor(idxF);
            const frac = idxF - i0;
            const t0 = Number(g.candles[i0].time || 0);
            const t1 = Number(g.candles[Math.min(n - 1, i0 + 1)].time || (t0 + tfSec));
            t = t0 + frac * (t1 - t0);
          }
        }
        if (Number.isFinite(p) && p > 100) return { t: (Number.isFinite(t) && t > 1000000) ? t : null, p: Number(p.toFixed(2)), unit: 's' };
      }
      return { t: null, p: null, unit: 's' };
    };

    const worldToPx = (t, p, nx, ny, w, h) => {
      const view = getViewKey();
      let x = (nx != null ? nx : 0) * w;
      let y = (ny != null ? ny : 0) * h;
      if (view === 'bookmap' && this.bookmap) {
        if (p != null && Number.isFinite(p) && typeof this.bookmap.priceToY === 'function') {
          const py = this.bookmap.priceToY(p);
          if (Number.isFinite(py)) y = py;
        }
        if (t != null && Number.isFinite(t) && typeof this.bookmap.timeToX === 'function') {
          const tx = this.bookmap.timeToX(t, Date.now());
          if (Number.isFinite(tx)) x = tx;
        }
      } else if (this.footprint) {
        const isCS = (view === 'candlestick');
        if (p != null && Number.isFinite(p)) {
          const py = (isCS && typeof this.footprint._lastCandlePToY === 'function')
            ? this.footprint._lastCandlePToY(p)
            : (typeof this.footprint.priceToY === 'function' ? this.footprint.priceToY(p) : null);
          if (Number.isFinite(py)) y = py;
        }
        if (t != null && Number.isFinite(t) && typeof this.footprint.timeToCandleX === 'function') {
          const tx = this.footprint.timeToCandleX(t);
          if (tx != null && Number.isFinite(tx)) x = tx;
        }
      }
      return { x, y };
    };

    const ptSegDist = (px, py, x1, y1, x2, y2) => {
      const dx = x2 - x1, dy = y2 - y1;
      const lenSq = dx * dx + dy * dy;
      if (lenSq < 1e-6) return Math.hypot(px - x1, py - y1);
      const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
      return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
    };

    const hitTestShape = (sh, px, py, w, h) => {
      if (!sh) return false;
      if (sh.type === 'box') {
        const a = worldToPx(sh.t1, sh.p1, sh.x1, sh.y1, w, h);
        const b = worldToPx(sh.t2, sh.p2, sh.x2, sh.y2, w, h);
        const bx = Math.min(a.x, b.x), by = Math.min(a.y, b.y);
        const bw = Math.abs(b.x - a.x), bh = Math.abs(b.y - a.y);
        return px >= bx - 6 && px <= bx + bw + 6 && py >= by - 6 && py <= by + bh + 6;
      }
      if (sh.type === 'hline') {
        const a = worldToPx(null, sh.p, 0, sh.y, w, h);
        return Math.abs(py - a.y) <= 9;
      }
      if (sh.type === 'trend') {
        const a = worldToPx(sh.t1, sh.p1, sh.x1, sh.y1, w, h);
        const b = worldToPx(sh.t2, sh.p2, sh.x2, sh.y2, w, h);
        return ptSegDist(px, py, a.x, a.y, b.x, b.y) <= 10;
      }
      if (sh.type === 'pen' && Array.isArray(sh.pts) && sh.pts.length > 1) {
        for (let i = 1; i < sh.pts.length; i++) {
          const p0 = sh.pts[i - 1], p1 = sh.pts[i];
          const a = worldToPx(p0[2], p0[3], p0[0], p0[1], w, h);
          const b = worldToPx(p1[2], p1[3], p1[0], p1[1], w, h);
          if (ptSegDist(px, py, a.x, a.y, b.x, b.y) <= 10) return true;
        }
        return false;
      }
      if (sh.type === 'text' && sh.text) {
        ctx.font = 'bold 11px JetBrains Mono, monospace';
        const tw = ctx.measureText(sh.text).width + 14;
        const a = worldToPx(sh.t, sh.p, sh.x, sh.y, w, h);
        return px >= a.x - 4 && px <= a.x + tw + 4 && py >= a.y - 14 && py <= a.y + 14;
      }
      return false;
    };

    const findHitIndex = (px, py, w, h) => {
      const list = getList();
      for (let i = list.length - 1; i >= 0; i--) {
        if (hitTestShape(list[i], px, py, w, h)) return i;
      }
      return -1;
    };

    const resizeCanvas = () => {
      const r = viewport.getBoundingClientRect();
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.max(1, Math.floor(r.width * dpr));
      canvas.height = Math.max(1, Math.floor(r.height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this._redrawUniversalOverlay();
    };

    const drawShape = (sh, w, h) => {
      if (!sh) return;
      const col = sh.color || '#facc15';
      ctx.save();
      ctx.strokeStyle = col;
      ctx.fillStyle = col;
      ctx.lineWidth = 1.8;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      if (sh.type === 'hline') {
        const y = worldToPx(null, sh.p, 0, sh.y, w, h).y;
        if (y < -20 || y > h + 20) { ctx.restore(); return; }
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
        ctx.setLineDash([]);
        const lbl = sh.label || (sh.p ? `$${Number(sh.p).toFixed(2)}` : '');
        if (lbl) {
          ctx.font = 'bold 9.5px JetBrains Mono, monospace';
          const tw = ctx.measureText(lbl).width + 10;
          ctx.fillStyle = 'rgba(7, 11, 20, 0.90)';
          ctx.fillRect(w - tw - 78, y - 8, tw, 16);
          ctx.strokeStyle = col;
          ctx.lineWidth = 1;
          ctx.strokeRect(w - tw - 78, y - 8, tw, 16);
          ctx.fillStyle = col;
          ctx.textAlign = 'left';
          ctx.textBaseline = 'middle';
          ctx.fillText(lbl, w - tw - 73, y);
        }
      } else if (sh.type === 'trend') {
        const a = worldToPx(sh.t1, sh.p1, sh.x1, sh.y1, w, h);
        const b = worldToPx(sh.t2, sh.p2, sh.x2, sh.y2, w, h);
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(a.x, a.y, 3, 0, Math.PI * 2);
        ctx.arc(b.x, b.y, 3, 0, Math.PI * 2);
        ctx.fill();
      } else if (sh.type === 'box') {
        const a = worldToPx(sh.t1, sh.p1, sh.x1, sh.y1, w, h);
        const b = worldToPx(sh.t2, sh.p2, sh.x2, sh.y2, w, h);
        const bx = Math.min(a.x, b.x), by = Math.min(a.y, b.y);
        const bw = Math.abs(b.x - a.x), bh = Math.abs(b.y - a.y);
        ctx.globalAlpha = 0.16;
        ctx.fillRect(bx, by, bw, bh);
        ctx.globalAlpha = 1.0;
        ctx.strokeRect(bx, by, bw, bh);
      } else if (sh.type === 'pen' && Array.isArray(sh.pts) && sh.pts.length > 1) {
        const p0 = worldToPx(sh.pts[0][2], sh.pts[0][3], sh.pts[0][0], sh.pts[0][1], w, h);
        ctx.beginPath();
        ctx.moveTo(p0.x, p0.y);
        for (let i = 1; i < sh.pts.length; i++) {
          const pi = worldToPx(sh.pts[i][2], sh.pts[i][3], sh.pts[i][0], sh.pts[i][1], w, h);
          ctx.lineTo(pi.x, pi.y);
        }
        ctx.stroke();
      } else if (sh.type === 'text' && sh.text) {
        const a = worldToPx(sh.t, sh.p, sh.x, sh.y, w, h);
        ctx.font = 'bold 11px JetBrains Mono, monospace';
        const tw = ctx.measureText(sh.text).width + 14;
        const th = 20;
        ctx.fillStyle = 'rgba(7, 11, 20, 0.92)';
        ctx.fillRect(a.x, a.y - th / 2, tw, th);
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.2;
        ctx.strokeRect(a.x, a.y - th / 2, tw, th);
        ctx.fillStyle = col;
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(sh.text, a.x + 7, a.y);
      }
      ctx.restore();
    };

    this._redrawUniversalOverlay = () => {
      const r = viewport.getBoundingClientRect();
      const w = r.width, h = r.height;
      ctx.clearRect(0, 0, w, h);
      if (!showDrawings) return;
      const list = getList();
      if (list.length === 0 && !curShape) return;
      ctx.save();
      // Clip drawings strictly inside chart area so panned boxes never overlap the right price axis
      const rightAxisClip = (getViewKey() === 'candlestick') ? 74 : 0;
      const bottomAxisClip = (getViewKey() === 'candlestick') ? 22 : 0;
      ctx.beginPath();
      ctx.rect(0, 0, Math.max(50, w - rightAxisClip), Math.max(50, h - bottomAxisClip));
      ctx.clip();
      for (let i = 0; i < list.length; i++) {
        if (activeTool === 'erase' && i === hoverEraseIdx) {
          drawShape({ ...list[i], color: '#ff3366' }, w, h);
        } else {
          drawShape(list[i], w, h);
        }
      }
      if (curShape) drawShape(curShape, w, h);
      ctx.restore();
    };

    const setTool = (t) => {
      activeTool = t;
      hoverEraseIdx = -1;
      bar.querySelectorAll('.draw-tool-btn').forEach(b => b.classList.toggle('active', b.dataset.dtool === t));
      const interactive = (bar.style.display !== 'none') && (t !== 'pan');
      canvas.style.pointerEvents = interactive ? 'auto' : 'none';
      canvas.style.cursor = interactive ? (t === 'text' ? 'text' : (t === 'erase' ? 'pointer' : 'crosshair')) : 'default';
      this._redrawUniversalOverlay();
    };

    const toggleBar = (open) => {
      const willOpen = (typeof open === 'boolean') ? open : (bar.style.display === 'none');
      bar.style.display = willOpen ? 'inline-flex' : 'none';
      btnToggle.classList.toggle('active', willOpen);
      if (!willOpen) setTool('pan');
      else setTool(activeTool === 'pan' ? 'trend' : activeTool);
    };

    btnToggle.addEventListener('click', () => toggleBar());
    const btnClose = document.getElementById('btnDrawClose');
    if (btnClose) btnClose.addEventListener('click', () => toggleBar(false));

    bar.querySelectorAll('.draw-tool-btn').forEach(b => {
      b.addEventListener('click', () => setTool(b.dataset.dtool || 'pan'));
    });
    bar.querySelectorAll('.draw-col-btn').forEach(b => {
      b.addEventListener('click', () => {
        activeColor = b.dataset.dcol || '#facc15';
        bar.querySelectorAll('.draw-col-btn').forEach(x => { x.style.border = (x === b) ? '2px solid #fff' : '1px solid #334155'; });
      });
    });

    const btnUndo = document.getElementById('btnDrawUndo');
    if (btnUndo) btnUndo.addEventListener('click', () => {
      const list = getList();
      if (list.length > 0) { list.pop(); saveStore(); this._redrawUniversalOverlay(); }
    });
    const btnVis = document.getElementById('btnDrawVis');
    if (btnVis) btnVis.addEventListener('click', () => {
      showDrawings = !showDrawings;
      btnVis.style.opacity = showDrawings ? '1' : '0.45';
      this._redrawUniversalOverlay();
    });
    const btnClr = document.getElementById('btnDrawClear');
    if (btnClr) btnClr.addEventListener('click', () => {
      store[getViewKey()] = [];
      saveStore();
      this._redrawUniversalOverlay();
      this.showToast('🗑️ Semua lukisan modul ini dipadam.');
    });

    const getRel = (e) => {
      const r = canvas.getBoundingClientRect();
      const cx = (e.touches && e.touches[0]) ? e.touches[0].clientX : e.clientX;
      const cy = (e.touches && e.touches[0]) ? e.touches[0].clientY : e.clientY;
      return {
        nx: Math.max(0, Math.min(1, (cx - r.left) / Math.max(1, r.width))),
        ny: Math.max(0, Math.min(1, (cy - r.top) / Math.max(1, r.height))),
        px: cx - r.left,
        py: cy - r.top,
        w: Math.max(1, r.width),
        h: Math.max(1, r.height),
      };
    };

    const deleteAtPoint = (pt) => {
      const idx = findHitIndex(pt.px, pt.py, pt.w, pt.h);
      if (idx >= 0) {
        const list = getList();
        list.splice(idx, 1);
        hoverEraseIdx = -1;
        saveStore();
        this._redrawUniversalOverlay();
        return true;
      }
      return false;
    };

    const onDown = (e) => {
      if (activeTool === 'pan') return;
      if (e.button === 2) return; // handled by contextmenu
      e.preventDefault();
      const pt = getRel(e);
      if (activeTool === 'erase') {
        deleteAtPoint(pt);
        return;
      }
      const wp = pxToWorld(pt.px, pt.py);
      if (activeTool === 'hline') {
        const lbl = wp.p ? `$${wp.p.toFixed(2)}` : '';
        getList().push({ type: 'hline', y: pt.ny, p: wp.p, color: activeColor, label: lbl });
        saveStore();
        this._redrawUniversalOverlay();
        return;
      }
      if (activeTool === 'text') {
        const txt = window.prompt('Taip nota / teks untuk diletakkan pada carta:');
        if (txt && txt.trim()) {
          getList().push({ type: 'text', x: pt.nx, y: pt.ny, t: wp.t, p: wp.p, color: activeColor, text: txt.trim().slice(0, 60) });
          saveStore();
          this._redrawUniversalOverlay();
        }
        return;
      }
      isDrawing = true;
      if (activeTool === 'trend' || activeTool === 'box') {
        curShape = { type: activeTool, x1: pt.nx, y1: pt.ny, x2: pt.nx, y2: pt.ny, t1: wp.t, p1: wp.p, t2: wp.t, p2: wp.p, color: activeColor };
      } else if (activeTool === 'pen') {
        curShape = { type: 'pen', pts: [[pt.nx, pt.ny, wp.t, wp.p]], color: activeColor };
      }
      this._redrawUniversalOverlay();
    };

    const onMove = (e) => {
      if (activeTool === 'erase' && !isDrawing) {
        const pt = getRel(e);
        const hi = findHitIndex(pt.px, pt.py, pt.w, pt.h);
        if (hi !== hoverEraseIdx) {
          hoverEraseIdx = hi;
          canvas.style.cursor = hi >= 0 ? 'pointer' : 'not-allowed';
          this._redrawUniversalOverlay();
        }
        return;
      }
      if (!isDrawing || !curShape) return;
      e.preventDefault();
      const pt = getRel(e);
      const wp = pxToWorld(pt.px, pt.py);
      if (curShape.type === 'trend' || curShape.type === 'box') {
        curShape.x2 = pt.nx;
        curShape.y2 = pt.ny;
        curShape.t2 = wp.t;
        curShape.p2 = wp.p;
      } else if (curShape.type === 'pen') {
        curShape.pts.push([pt.nx, pt.ny, wp.t, wp.p]);
      }
      this._redrawUniversalOverlay();
    };

    const onUp = () => {
      if (!isDrawing || !curShape) return;
      isDrawing = false;
      getList().push(curShape);
      curShape = null;
      saveStore();
      this._redrawUniversalOverlay();
    };

    canvas.addEventListener('contextmenu', (e) => {
      if (bar.style.display === 'none') return;
      const pt = getRel(e);
      if (deleteAtPoint(pt)) {
        e.preventDefault();
      }
    });
    canvas.addEventListener('mousedown', onDown);
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    canvas.addEventListener('touchstart', onDown, { passive: false });
    canvas.addEventListener('touchmove', onMove, { passive: false });
    canvas.addEventListener('touchend', onUp);

    if (typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(() => resizeCanvas()).observe(viewport);
    } else {
      window.addEventListener('resize', resizeCanvas);
    }
    resizeCanvas();

    // v197.0: Live 60fps world-coordinate sync loop (runs zero-cost when no drawings exist)
    const syncOverlayLoop = () => {
      if (showDrawings && (getList().length > 0 || curShape)) {
        this._redrawUniversalOverlay();
      }
      requestAnimationFrame(syncOverlayLoop);
    };
    requestAnimationFrame(syncOverlayLoop);
  }

  // v198.0: Admin Institutional Control Center (Kill Switch · Risk Limits · Strategy Toggles · Large Lot · Controlled Martingale)
  _initInstitutionalControlCenter() {
    const btnKill = document.getElementById('btnAdminKillSwitch');
    const btnSave = document.getElementById('btnSaveInstControl');
    if (!btnKill || !btnSave) return;

    let killActive = false;
    const renderKillBtn = () => {
      btnKill.textContent = killActive ? '🚨 KILL SWITCH: AKTIF (KLIK BUKA)' : '🚨 EMERGENCY KILL SWITCH: OFF';
      btnKill.style.background = killActive ? '#dc2626' : 'rgba(239,68,68,0.22)';
      btnKill.style.color = killActive ? '#ffffff' : '#fca5a5';
    };

    const applyConfigToUi = (cfg) => {
      if (!cfg) return;
      killActive = !!cfg.kill_switch_active;
      renderKillBtn();
      const setV = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.value = v; };
      const setC = (id, v) => { const el = document.getElementById(id); if (el) el.checked = !!v; };
      const r = cfg.risk || {};
      const m = cfg.martingale || {};
      const sc = cfg.scanners || {};
      setV('icRiskTrade', r.risk_per_trade_pct ?? 0.5);
      setV('icMaxDailyLoss', r.max_daily_loss_pct ?? 2.0);
      setV('icMaxSpread', r.max_spread ?? 0.85);
      setV('icMaxOpen', r.max_open_trades ?? 3);
      setV('icLargeLotBand', cfg.large_lot_min_band ?? 20);
      setC('icAiEnabled', cfg.ai_enabled !== false);
      setC('icMartEnabled', !!m.enabled);
      setV('icMartMode', m.mode || 'FIXED_LOT');
      setV('icMartMaxLayers', m.max_layers ?? 3);
      setV('icMartMult', m.multiplier ?? 1.0);
      setV('icMartMaxLoss', m.max_basket_loss_usd ?? 50);
      setV('icMartBasketTp', m.basket_tp_usd ?? 25);
      setV('icMartMaxLots', m.max_total_lots ?? 0.10);
      document.querySelectorAll('.ic-scan-chk').forEach((chk) => {
        const k = chk.getAttribute('data-skey');
        if (k && Object.prototype.hasOwnProperty.call(sc, k)) chk.checked = !!sc[k];
      });
      const logEl = document.getElementById('icAuditLogText');
      if (logEl && Array.isArray(cfg.audit_log) && cfg.audit_log.length > 0) {
        const last = cfg.audit_log[cfg.audit_log.length - 1];
        logEl.textContent = `[${last.time}] (${last.actor}) ${last.summary}`;
      }
    };

    const loadControl = async () => {
      try {
        const res = await fetch('/api/admin/institutional_control', { credentials: 'include' });
        if (!res.ok) return;
        const data = await res.json();
        if (data && data.config) applyConfigToUi(data.config);
      } catch (_) {}
    };

    btnKill.addEventListener('click', async () => {
      const nextState = !killActive;
      try {
        const res = await fetch('/api/admin/kill_switch', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ active: nextState, reason: 'Admin 1-Click Toggle' }),
        });
        const data = await res.json();
        if (res.ok && data.config) {
          applyConfigToUi(data.config);
          this.showToast(data.message || 'Status Kill Switch dikemas kini.');
        }
      } catch (_) {}
    });

    btnSave.addEventListener('click', async () => {
      const scanners = {};
      document.querySelectorAll('.ic-scan-chk').forEach((chk) => {
        const k = chk.getAttribute('data-skey');
        if (k) scanners[k] = !!chk.checked;
      });
      const payload = {
        ai_enabled: !!document.getElementById('icAiEnabled')?.checked,
        large_lot_min_band: parseInt(document.getElementById('icLargeLotBand')?.value || '20', 10),
        risk: {
          risk_per_trade_pct: parseFloat(document.getElementById('icRiskTrade')?.value || '0.5'),
          max_daily_loss_pct: parseFloat(document.getElementById('icMaxDailyLoss')?.value || '2.0'),
          max_spread: parseFloat(document.getElementById('icMaxSpread')?.value || '0.85'),
          max_open_trades: parseInt(document.getElementById('icMaxOpen')?.value || '3', 10),
        },
        martingale: {
          enabled: !!document.getElementById('icMartEnabled')?.checked,
          mode: String(document.getElementById('icMartMode')?.value || 'FIXED_LOT'),
          max_layers: parseInt(document.getElementById('icMartMaxLayers')?.value || '3', 10),
          multiplier: parseFloat(document.getElementById('icMartMult')?.value || '1.0'),
          max_basket_loss_usd: parseFloat(document.getElementById('icMartMaxLoss')?.value || '50'),
          basket_tp_usd: parseFloat(document.getElementById('icMartBasketTp')?.value || '25'),
          max_total_lots: parseFloat(document.getElementById('icMartMaxLots')?.value || '0.10'),
        },
        scanners,
      };
      try {
        const res = await fetch('/api/admin/institutional_control', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (res.ok && data.config) {
          applyConfigToUi(data.config);
          this.showToast(data.message || '✅ Tetapan Institusi disimpan!');
        } else {
          this.showToast(data.detail || '❌ Gagal menyimpan tetapan Admin.');
        }
      } catch (_) {}
    });

    const tabAdminBtn = document.getElementById('tabBtnAdmin');
    if (tabAdminBtn) tabAdminBtn.addEventListener('click', () => loadControl());
    setTimeout(() => loadControl(), 1200);
  }

  // v200.0: Global 1-Click Auto Trendline Toggle across ALL 4 Modules (Bookmap, Cluster, Footprint & Lilin)
  _initAutoTrendlineToggle() {
    const btn = document.getElementById('btnToggleAutoTL');
    if (!btn) return;
    const KEY = 'gringgo_auto_tl_v200';
    let isOn = true;
    try {
      const saved = localStorage.getItem(KEY);
      if (saved === '0' || saved === 'false') isOn = false;
    } catch (_) {}

    const applyState = (on) => {
      isOn = !!on;
      if (this.bookmap) this.bookmap.showAutoTrendline = isOn;
      if (this.footprint) this.footprint.showAutoTrendline = isOn;
      btn.classList.toggle('active', isOn);
      btn.style.borderColor = isOn ? '#38bdf8' : '#334155';
      btn.style.color = isOn ? '#38bdf8' : '#64748b';
      btn.style.opacity = isOn ? '1' : '0.65';
      try { localStorage.setItem(KEY, isOn ? '1' : '0'); } catch (_) {}
    };

    applyState(isOn);
    btn.addEventListener('click', () => {
      applyState(!isOn);
      this.showToast(isOn ? '📐 Auto Trendline (Semua 4 Modul): ON' : '📐 Auto Trendline (Semua 4 Modul): OFF');
    });

    // v201.0: 1-Click Visual Market Structure Toggle (HH/HL/LH/LL, BOS, CHOCH & 50% EQ)
    const btnMs = document.getElementById('btnToggleMS');
    if (btnMs) {
      const MS_KEY = 'gringgo_visual_ms_v201';
      let msOn = true;
      try {
        const sMs = localStorage.getItem(MS_KEY);
        if (sMs === '0' || sMs === 'false') msOn = false;
      } catch (_) {}
      const applyMs = (on) => {
        msOn = !!on;
        if (this.footprint) this.footprint.showVisualMarketStructure = msOn;
        btnMs.classList.toggle('active', msOn);
        btnMs.style.borderColor = msOn ? '#a855f7' : '#334155';
        btnMs.style.color = msOn ? '#c084fc' : '#64748b';
        btnMs.style.opacity = msOn ? '1' : '0.65';
        try { localStorage.setItem(MS_KEY, msOn ? '1' : '0'); } catch (_) {}
      };
      applyMs(msOn);
      btnMs.addEventListener('click', () => {
        applyMs(!msOn);
        this.showToast(msOn ? '🏛️ Market Structure Visual (HH/HL/BOS/CHOCH/EQ): ON' : '🏛️ Market Structure Visual: OFF');
      });
    }

    // v205.0: 1-Click ML-SMC KNN Overlay Toggle (+CHoCH/-CHoCH 80%/100%★ & TP1/TP2/TP3 Box)
    const btnMl = document.getElementById('btnToggleMlSmc');
    if (btnMl) {
      const ML_KEY = 'gringgo_ml_smc_v205';
      let mlOn = true;
      try {
        const sMl = localStorage.getItem(ML_KEY);
        if (sMl === '0' || sMl === 'false') mlOn = false;
      } catch (_) {}
      const applyMl = (on) => {
        mlOn = !!on;
        if (this.footprint) this.footprint.showMlSmcOverlay = mlOn;
        btnMl.classList.toggle('active', mlOn);
        btnMl.style.borderColor = mlOn ? '#22d3ee' : '#334155';
        btnMl.style.color = mlOn ? '#67e8f9' : '#64748b';
        btnMl.style.opacity = mlOn ? '1' : '0.65';
        try { localStorage.setItem(ML_KEY, mlOn ? '1' : '0'); } catch (_) {}
      };
      applyMl(mlOn);
      btnMl.addEventListener('click', () => {
        applyMl(!mlOn);
        this.showToast(mlOn ? '🤖 ML-SMC KNN (+CHoCH 80%·100%★ & Kotak TP): ON' : '🤖 ML-SMC KNN Overlay: OFF');
      });
    }

    // v206.0: 1-Click Harmonic PRZ XABCD Overlay Toggle (Gartley · Bat · Shark · AB=CD)
    const btnHarm = document.getElementById('btnToggleHarmonic');
    if (btnHarm) {
      const HARM_KEY = 'gringgo_harmonic_v206';
      let harmOn = true;
      try {
        const sHm = localStorage.getItem(HARM_KEY);
        if (sHm === '0' || sHm === 'false') harmOn = false;
      } catch (_) {}
      const applyHarm = (on) => {
        harmOn = !!on;
        if (this.footprint) this.footprint.showHarmonicOverlay = harmOn;
        btnHarm.classList.toggle('active', harmOn);
        btnHarm.style.borderColor = harmOn ? '#f472b6' : '#334155';
        btnHarm.style.color = harmOn ? '#f9a8d4' : '#64748b';
        btnHarm.style.opacity = harmOn ? '1' : '0.65';
        try { localStorage.setItem(HARM_KEY, harmOn ? '1' : '0'); } catch (_) {}
      };
      applyHarm(harmOn);
      btnHarm.addEventListener('click', () => {
        applyHarm(!harmOn);
        this.showToast(harmOn ? '🦋 Harmonic PRZ XABCD (Gartley·Bat·Shark·AB=CD): ON' : '🦋 Harmonic PRZ Overlay: OFF');
      });
    }
  }

}

window.addEventListener('DOMContentLoaded', () => {
  window.app = new App();
  window.orderFlowApp = window.app;
  if (typeof window.app._initUniversalDrawStudio === 'function') {
    window.app._initUniversalDrawStudio();
  }
  if (typeof window.app._initInstitutionalControlCenter === 'function') {
    window.app._initInstitutionalControlCenter();
  }
  if (typeof window.app._initAutoTrendlineToggle === 'function') {
    window.app._initAutoTrendlineToggle();
  }
});
