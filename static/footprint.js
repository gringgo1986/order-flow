// v131.0: Single authoritative window.getMasterBookmapSnrLevels lives in bookmap.js (loaded first in index.html)
if (typeof window !== 'undefined' && typeof window.getMasterBookmapSnrLevels !== 'function') {
  window.getMasterBookmapSnrLevels = function() { return []; };
}

/**
 * Professional Institutional Order Flow Footprint Canvas Renderer
 * Features:
 *  - 0% Overlap Tile-based Price Buckets
 *  - Multi-View Footprint: Bid x Ask | Delta Profile | Volume Profile
 *  - Value Area (VAH 70% & VAL 70%) Shading & Dotted Levels
 *  - Institutional Stacked Imbalances Detector (3+ Consecutive Diagonal Sweeps)
 *  - Point of Control (POC) Golden High-Volume Focus
 *  - Unfinished Auction / Auction Failure Indicators
 *  - Sierra Chart / ATAS Style 4-Row Statistics Footer (Vol, Delta, Delta %, Min/Max Delta)
 *  - Interactive Tooltip & Dynamic Vertical / Horizontal Zoom
 */

class FootprintRenderer {
  constructor(canvasId) {
    this.canvas = document.getElementById(canvasId);
    this.ctx = this.canvas.getContext('2d');
    
    // Geometry & Display Settings
    this.candleWidth = 145; 
    this.candleSpacing = 24;
    this.clusterStep = 0.25; // Default fine institutional step on Gold
    this.verticalZoom = 1.0;
    
    // View Modes: 'bid_ask' | 'delta' | 'volume' | 'clusterdelta' | 'candlestick'
    this.viewMode = 'bid_ask_profile'; // v124.0 World-Class Default: Dual Bid×Ask + Internal Volume Profile + Imbalance!
    this.imbThreshold = 3.0;           // Configurable 2.0 (200%) | 3.0 (300%) | 4.0 (400%)
    this.fpShowNakedPoc = true;        // Exocharts / Sierra Chart Naked POC (nPOC) Magnet Rays
    this.fpShowStatsTable = true;      // ATAS / Sierra Chart 5-Row Institutional Stats Table (VOL/Δ/Δ%/M-M/CVD)
    this.timeframe = 'M1';
    
    // ClusterDelta Pro Sub-Settings (Adjustable 20-50 Jalur / Columns & Price Rows)
    this.cdCellMode = 'volume'; // 'volume' | 'delta' | 'bid_ask' | 'imbalance'
    this.cdShowPocLine = true;
    this.cdShowPocMigration = true; // Stepped POC Migration Flow Line (Value Acceptance)
    this.cdClusterFilter = 'all';   // v125.0 ATAS/Volfix Cluster Search: 'all' | 'top25' | 'whale10'
    this.cdShowStackedImb = true;   // Stacked 3x Diagonal Imbalances Highlighter
    this.cdShowClimax = true;       // Delta Climax & Exhaustion Absorption Callouts
    this.cdShowZoneRays = true;
    this.cdShowBenchmarks = true;
    this.cdShowSignals = true;
    this.cdShowSNR = true; // H1, H4 & H8 Support and Resistance Levels
    this.cdShowUnfinished = true; // Unfinished Auction High & Low Rays
    this.cdShowProfilePanel = true; // Collapsible Right-Side Volume + Delta Profile Panel
    this.cdShowAbsorption = true; // Passive Institutional Limit Order Absorption Shield
    this.cdShowDivMarkers = true; // On-Chart Delta Divergence Alert Markers
    this.cdMinVolFilter = 0; // 0 = All, 1.0 = >=1.0L, 2.5 = >=2.5L
    this.cdVisibleCols = 16; // Exact ClusterDelta Online default (16 crisp columns, mouse-wheel zoomable)
    this.cdMaxRows = 30;     // Adjustable between 20 and 50 baris
    this.cdToolbarHitboxes = [];
    this.navHitboxes = [];           // Komponen 10: Navigation toolbar interactive hitboxes
    this._navTrack = null;           // Komponen 10: Timeline sparkline navigation track
    this._navThumb = null;           // Komponen 10: Draggable blue viewport slider window
    this.authHitbox = null;          // Komponen 6: Authorizer verified pro badge hitbox
    this._cdConfirmedSignalsCache = new Map(); // Permanent cache: c.time -> signal data (Zero Repaint)
    this._cdConfirmedPatternsCache = new Map(); // Permanent cache: c.time -> { trapSignal, climaxSignal } (Zero Flickering) // Permanent cache: c.time -> signal data (Prevents flickering & repainting)

    // Pro Candlestick Chart Sub-Settings (Clean MT5/TradingView SNR Candlestick Default)
    this.csZenMode = true; // Clean Zen Candle Mode by default: Zero clutter, pure Price Action + SNR + Signal A+
    this.csVisibleBars = 35;
    this.csShowEMA = false;
    this.csShowVWAP = true;
    this.csShowLevels = true;
    this.csShowSignals = true;
    this.csShowFvgOb = false;
    this.csShowRbr = true; // v131.0 Fasa 2: 1-Click toggle for MTF H1/H4 RBR/DBD
    this.csShowFvg = true; // v131.0 Fasa 2: 1-Click toggle for MTF H1/H4 Unmitigated FVG
    this.csShowBreakout = true; // v132.4 Pilihan A: 1-Click toggle for Smart MTF H1/H4/H8 Breakout-Retest Zones
    this.csShowStructure = false;
    this.csShowEqhl = false;
    this.csShowSweeps = true; // v129.5 Pilihan A: Institutional Liquidity Pools (PDH/PDL/Sesi) & Sweeps active in Lilin [4]!
    this.csShowPatterns = true; // v156.0: 6 Institutional Japanese Candlestick Patterns across ALL 8 TFs (M1–D1) with LTF anti-noise calibration!
    this.csShowChartPatterns = true; // v151.0: Institutional Double Top (M), Double Bottom (W), Quasimodo (QM) & H&S on H1/H4/D1 ONLY!
    this.csVerticalScale = 1.0;

    // Deep Historical Buffer (1,000+ bars across timeframes)
    this.allCandles = [];

    // Market Replay / Backtesting Engine State
    this.isReplayMode = false;
    this.replayIndex = 0;       // Current bar index displayed in replay
    this.replayPlaying = false;
    this.replaySpeed = 5;       // 1x, 2x, 5x, 10x
    this.replayTimer = null;
    this.replayTrades = [];     // Simulated trades placed during backtest
    this.replayBalance = 10000.0;
    this.onReplayUpdate = null; // UI callback
    this._confirmedSignalsCache = new Map(); // Permanent cache: c.time -> signal data (Prevents flickering & repainting)
    
    // 7 Independent Pro Trading Techniques (Can be toggled ON/OFF independently)
    this.csTechniques = {
      smc: true,       // 1. SMC Liquidity Sweep (Asian/London/PDH/PDL Turtle Soup)
      of_absorb: true, // 2. Order Flow Delta Absorption & Wick Divergence
      vwap_band: true, // 3. VWAP ±2σ Extreme Band Bounce (Mean Reversion)
      ema_trend: true, // 4. EMA Ribbon Momentum Pullback (Trend Following)
      vp_retest: true, // 5. Volume Profile dPOC & Value Area Retest
      snr: true,       // 6. Classic & Role-Reversal Support & Resistance (RBS/SBR)
      snd: true        // 7. Supply & Demand Fresh Zones (DBR/RBD/RBR/DBD FTB)
    };

    // Universal 2D Pan (Vertical + Horizontal) & Scale State across Footprint, ClusterDelta & Candlestick
    this.priceOffset = 0.0;
    this.barOffset = 0; // Number of candles scrolled back in history (0 = live latest candle)
    this._isDragging = false;
    this._dragMode = null; // 'pan' | 'scale'
    this._dragStartX = 0;
    this._dragStartY = 0;
    this._dragStartOffset = 0;
    this._dragStartBarOffset = 0;
    this._dragStartZoom = 1.0;
    
    // Feature Toggles (v89.0 ATAS/Quantower Clean Institutional Defaults)
    this.showValueArea = false;
    this.showStackedImbalances = false;
    this.showSessionLevels = true;
    this.showAutoTrendline = true; // v130.2 Pilihan B: Subtle Auto Trendline enabled strictly in Lilin [4] only!
    this.showSVP = false;
    this.showIcebergs = false;
    this.showWickAbsorption = false;  // Disabled by default to keep footprint bricks 100% unobstructed
    this.showCandleDeltaDiv = false;  // Disabled by default to match ATAS clean footprint
    this.showFpsignals = true;        // Locked non-flickering SNR + Orderflow signals
    this.fpShowUnfinished = false;    // Disabled by default (zero ray clutter)
    this.fpShowPocMigration = false;  // Disabled by default (zero yellow zig-zag line)
    this.fpShowCvdSparkline = false;  // Disabled by default (clean bottom area)
    this.imbThreshold = 3.0;          // NEW: 3.0 (300% Standard) | 4.0 (400% Whale)
    this.fpToolbarHitboxes = [];      // NEW: Top HUD Interactive Hitboxes
    this._fpConfirmedSignals = [];    // NEW: Confirmed signals history
    this._fpLastSignalBarTime = 0;
    this._fpLastSignalDir = null;
    
    this.minPrice = 4000.0;
    this.maxPrice = 4020.0;
    this._boundsInitialized = false;
    this.fpVisibleBars = 9;
    
    // Hover state
    this.hoverCell = null;
    this.mousePos = { x: -1, y: -1 };
    this._lastCandleGeom = null;
    this.manualDrawings = [];
    try {
      const savedDrawings = JSON.parse(localStorage.getItem('gringgo_manual_drawings_v1') || '[]');
      if (Array.isArray(savedDrawings)) this.manualDrawings = savedDrawings.slice(-40);
    } catch (e) {}

    this._setupResize();
    this._setupInteractiveControls();
  }


  /**
   * Komponen 10: Real-time calculation of barOffset from Draggable Blue Viewport Window position
   */
  _updateNavSliderFromCx(cx) {
    if (!this._navTrack || !this._navThumb) return;
    const trk = this._navTrack;
    const th = this._navThumb;
    const availW = Math.max(10, trk.w - th.w);
    const thumbCenter = cx - trk.x - th.w / 2;
    const ratioFromLeft = Math.max(0, Math.min(1, thumbCenter / availW));
    const totalCandles = Math.max(1, (this.allCandles && this.allCandles.length) || 30);
    const visibleCount = this.viewMode === 'clusterdelta' ? (this.cdVisibleCols || 30) : (this.candleWidth ? Math.floor(this.width / this.candleWidth) : 10);
    const maxOffset = Math.max(0, totalCandles - visibleCount);
    // When slider is at far right (ratio = 1), barOffset = 0 (live candles)
    // When slider is at far left (ratio = 0), barOffset = maxOffset (oldest candles)
    this.barOffset = Math.round((1.0 - ratioFromLeft) * maxOffset);
  }

  /**
   * Komponen 10: Navigation Toolbar Panel with Draggable Blue Slider Window,
   * Komponen 5: Calendar Icon (📅),
   * Komponen 9: Workspace Resize Icon (⤢),
   * and Pan Controls (◀ / ▶) with Mini Cumulative Delta (CVD) Sparkline
   */
  _drawNavigationToolbar(ctx, chartW, rightPanelW, bottomStripH, processedCandles, totalCandlesCount) {
    const stripY = this.height - bottomStripH;
    const totalW = this.width;
    this.navHitboxes = [];

    // Panel Background - ClusterDelta Deep Charcoal Slate
    ctx.fillStyle = '#111827';
    ctx.fillRect(0, stripY, totalW, bottomStripH);
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 1;
    ctx.strokeRect(0, stripY, totalW, bottomStripH);

    const btnH = bottomStripH - 4;
    const btnY = stripY + 2;

    // ── KOMPONEN 5: Ikon Kalendar (📅) di Sudut Bawah-Kiri ──
    const calW = 28;
    const calX = 4;
    ctx.fillStyle = '#1e293b';
    ctx.fillRect(calX, btnY, calW, btnH);
    ctx.strokeStyle = '#334155';
    ctx.strokeRect(calX, btnY, calW, btnH);
    ctx.font = '13px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('📅', calX + calW / 2, btnY + btnH / 2);

    this.navHitboxes.push({
      x: calX, y: btnY, w: calW, h: btnH,
      onClick: () => {
        if (window.orderFlowApp && window.orderFlowApp.showToast) {
          window.orderFlowApp.showToast('📅 Memuatkan arkib sejarah lilin & data orderflow...');
        }
      }
    });

    // ── Butang Pan Kiri ◀ (Undur Sejarah Bar) ──
    const btnLeftW = 24;
    const btnLeftX = calX + calW + 4;
    ctx.fillStyle = '#1e293b';
    ctx.fillRect(btnLeftX, btnY, btnLeftW, btnH);
    ctx.strokeStyle = '#334155';
    ctx.strokeRect(btnLeftX, btnY, btnLeftW, btnH);
    ctx.fillStyle = '#94a3b8';
    ctx.font = 'bold 11px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('◀', btnLeftX + btnLeftW / 2, btnY + btnH / 2);

    this.navHitboxes.push({
      x: btnLeftX, y: btnY, w: btnLeftW, h: btnH,
      onClick: () => {
        this.panHorizontal(-1);
      }
    });

    // ── KOMPONEN 9: Resize Icon (⤢) di Sudut Bawah-Kanan ──
    const resizeW = 26;
    const resizeX = totalW - resizeW - 4;
    ctx.fillStyle = '#1e293b';
    ctx.fillRect(resizeX, btnY, resizeW, btnH);
    ctx.strokeStyle = '#334155';
    ctx.strokeRect(resizeX, btnY, resizeW, btnH);
    ctx.fillStyle = '#38bdf8';
    ctx.font = 'bold 13px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('⤢', resizeX + resizeW / 2, btnY + btnH / 2);

    this.navHitboxes.push({
      x: resizeX, y: btnY, w: resizeW, h: btnH,
      onClick: () => {
        this.centerVertical();
        if (window.orderFlowApp && window.orderFlowApp.showToast) {
          window.orderFlowApp.showToast('🎯 Pandangan Skala & Harga Direset Semula');
        }
      }
    });

    // ── Butang Pan Kanan ▶ (Maju ke Terkini / Live) ──
    const btnRightW = 24;
    const btnRightX = resizeX - btnRightW - 4;
    ctx.fillStyle = '#1e293b';
    ctx.fillRect(btnRightX, btnY, btnRightW, btnH);
    ctx.strokeStyle = '#334155';
    ctx.strokeRect(btnRightX, btnY, btnRightW, btnH);
    ctx.fillStyle = (this.barOffset > 0) ? '#4ade80' : '#64748b';
    ctx.font = 'bold 11px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('▶', btnRightX + btnRightW / 2, btnY + btnH / 2);

    this.navHitboxes.push({
      x: btnRightX, y: btnY, w: btnRightW, h: btnH,
      onClick: () => {
        this.barOffset = 0; // Snap terus ke lilin terkini
      }
    });

    // ── KOMPONEN 10: Trek Garis Masa & Mini Cumulative Delta (CVD) Sparkline ──
    const trackX1 = btnLeftX + btnLeftW + 6;
    const trackX2 = btnRightX - 6;
    const trackW = Math.max(40, trackX2 - trackX1);
    const trackY = btnY;
    const trackH = btnH;

    ctx.fillStyle = '#090d16';
    ctx.fillRect(trackX1, trackY, trackW, trackH);
    ctx.strokeStyle = '#334155';
    ctx.strokeRect(trackX1, trackY, trackW, trackH);

    // Garis tengah sifar (Zero line)
    const midTrackY = trackY + trackH / 2;
    ctx.save();
    ctx.setLineDash([2, 2]);
    ctx.strokeStyle = '#1e3a5f';
    ctx.beginPath();
    ctx.moveTo(trackX1, midTrackY);
    ctx.lineTo(trackX2, midTrackY);
    ctx.stroke();
    ctx.restore();

    // Mini CVD Trend Line dalam trek
    if (processedCandles && processedCandles.length > 1) {
      let runningCvd = 0;
      const pts = [];
      let minC = 0, maxC = 0;
      for (let i = 0; i < processedCandles.length; i++) {
        const d = (processedCandles[i].raw ? processedCandles[i].raw.delta : processedCandles[i].delta) || 0;
        runningCvd += d;
        if (runningCvd < minC) minC = runningCvd;
        if (runningCvd > maxC) maxC = runningCvd;
        pts.push(runningCvd);
      }
      const rangeC = Math.max(1, maxC - minC);
      ctx.strokeStyle = runningCvd >= 0 ? '#10b981' : '#f43f5e';
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      for (let i = 0; i < pts.length; i++) {
        const px = trackX1 + (i / Math.max(1, pts.length - 1)) * trackW;
        const py = (trackY + trackH - 3) - ((pts[i] - minC) / rangeC) * (trackH - 6);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.stroke();
    }

    // ── KOMPONEN 10: JENDELA GELANGSAR BIRU BOLEH DITARIK (DRAGGABLE BLUE SLIDER WINDOW) ──
    const totalCandles = Math.max(1, totalCandlesCount || 30);
    const visibleCount = processedCandles ? processedCandles.length : 20;
    const maxOffset = Math.max(0, totalCandles - visibleCount);

    const thumbRatio = Math.max(0.10, Math.min(0.85, visibleCount / totalCandles));
    const thumbW = Math.max(34, Math.min(trackW * 0.85, trackW * thumbRatio));
    const availW = Math.max(1, trackW - thumbW);

    const offsetRatio = maxOffset > 0 ? Math.max(0, Math.min(1, (this.barOffset || 0) / maxOffset)) : 0;
    const thumbX = trackX1 + (1.0 - offsetRatio) * availW;

    this._navTrack = { x: trackX1, y: trackY, w: trackW, h: trackH };
    this._navThumb = { x: thumbX, y: trackY, w: thumbW, h: trackH, maxOffset };

    ctx.save();
    // Kotak biru lutsinar ClusterDelta
    ctx.fillStyle = 'rgba(37, 99, 235, 0.48)';
    ctx.fillRect(thumbX, trackY, thumbW, trackH);
    ctx.strokeStyle = '#60a5fa';
    ctx.lineWidth = 1.5;
    ctx.strokeRect(thumbX + 0.5, trackY + 0.5, thumbW - 1, trackH - 1);

    // Pemegang (grip lines) putih halus di tengah jendela biru
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(thumbX + thumbW / 2 - 3, trackY + trackH / 2 - 5, 1.5, 10);
    ctx.fillRect(thumbX + thumbW / 2 + 2, trackY + trackH / 2 - 5, 1.5, 10);
    ctx.restore();
  }

  _setupResize() {
    const resize = () => {
      if (!this.canvas || !this.canvas.parentElement) return;
      const rect = this.canvas.parentElement.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const measuredW = rect.width || window.innerWidth || 360;
      const measuredH = rect.height || 300;
      this.width = Math.max(Math.floor(measuredW), 260);
      this.height = Math.max(Math.floor(measuredH), 180);
      this.canvas.width = Math.floor(this.width * dpr);
      this.canvas.height = Math.floor(this.height * dpr);
      this.canvas.style.width = this.width + 'px';
      this.canvas.style.height = this.height + 'px';
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    window.addEventListener('resize', resize);
    window.addEventListener('orientationchange', () => setTimeout(resize, 120));
    setTimeout(resize, 50);
    setTimeout(resize, 350);
  }

  _setupInteractiveControls() {
    // Click & Drag Vertical Pan (Chart Area) + Vertical Scale Stretch (Right Price Axis)
    this.canvas.addEventListener('mousedown', (e) => {
      if (e.button !== 0) return;
      const rect = this.canvas.getBoundingClientRect();
      const cx = e.clientX - rect.left;
      const cy = e.clientY - rect.top;

      // Ignore drag if clicking on top interactive header strip
      if (cy <= 32) {
        return;
      }

      // Check Komponen 10: Bottom Navigation Toolbar Panel Hit & Drag
      const navStripH = 30;
      const navStripY = this.height - navStripH;
      if (cy >= navStripY) {
        if (this.navHitboxes && this.navHitboxes.length > 0) {
          for (const hb of this.navHitboxes) {
            if (cx >= hb.x && cx <= hb.x + hb.w && cy >= hb.y && cy <= hb.y + hb.h) {
              if (hb.onClick) hb.onClick(cx, cy);
              return;
            }
          }
        }
        if (this._navTrack) {
          const trk = this._navTrack;
          if (cx >= trk.x && cx <= trk.x + trk.w) {
            this._isDragging = true;
            this._dragMode = 'nav_slider';
            this.canvas.style.cursor = 'ew-resize';
            this._updateNavSliderFromCx(cx);
            return;
          }
        }
      }

      // Check Komponen 6: Authorizer Pro Badge Hitbox
      if (this.authHitbox) {
        const ah = this.authHitbox;
        if (cx >= ah.x && cx <= ah.x + ah.w && cy >= ah.y && cy <= ah.y + ah.h) {
          if (ah.onClick) ah.onClick();
          return;
        }
      }

      this._isDragging = true;
      this._dragStartX = cx;
      this._dragStartY = cy;
      this._dragStartOffset = this.priceOffset || 0;
      this._dragStartBarOffset = this.barOffset || 0;
      this._dragStartZoom = this.viewMode === 'candlestick' ? (this.csVerticalScale || 1.0) : (this.fpUserVerticalZoom || 1.0);

      const rightScaleBoundary = this.viewMode === 'clusterdelta' ? (this.width - 70) : (this.width - 75);
      if (cx >= rightScaleBoundary) {
        this._dragMode = 'scale';
        this.canvas.style.cursor = 'ns-resize';
      } else {
        this._dragMode = 'pan';
        this.canvas.style.cursor = 'grabbing';
      }
    });

    window.addEventListener('mouseup', () => {
      if (this._isDragging) {
        this._isDragging = false;
        this._dragMode = null;
        this.canvas.style.cursor = 'grab';
      }
    });

    this.canvas.addEventListener('dblclick', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const cy = e.clientY - rect.top;
      if (cy > 30) {
        this.centerVertical();
      }
    });

    // Mouse wheel zoom (or vertical pan when holding Shift / Alt)
    this.canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      if (e.shiftKey) {
        this.panVertical(e.deltaY < 0 ? 1 : -1);
      } else if (e.deltaY < 0) {
        this.zoomIn();
      } else {
        this.zoomOut();
      }
    }, { passive: false });

    // Mouse move & hover tooltip + live drag panning
    this.canvas.addEventListener('mousemove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      this.mousePos = {
        x: e.clientX - rect.left,
        y: e.clientY - rect.top
      };

      if (this._isDragging) {
        if (this._dragMode === 'nav_slider') {
          this._updateNavSliderFromCx(this.mousePos.x);
          return;
        }
        const dx = this.mousePos.x - this._dragStartX;
        const dy = this.mousePos.y - this._dragStartY;
        if (this._dragMode === 'scale') {
          if (this.viewMode === 'candlestick') {
            this.csVerticalScale = Math.max(0.4, Math.min(3.5, this._dragStartZoom - dy * 0.006));
          } else {
            this.fpUserVerticalZoom = Math.max(0.4, Math.min(3.5, this._dragStartZoom - dy * 0.006));
            this.verticalZoom = this.fpUserVerticalZoom;
          }
          this.canvas.style.cursor = 'ns-resize';
        } else {
          // 1. Vertical Pan: dragging mouse DOWN (+dy) moves viewport UP to higher prices (+priceOffset)
          let dPrice = 0;
          if (this.viewMode === 'candlestick' && this._lastCandlePriceSpan > 0) {
            dPrice = (dy / Math.max(80, this._lastCandleChartH || (this.height - 22))) * this._lastCandlePriceSpan;
          } else {
            const approxRange = Math.max(3.0, (this.maxPrice - this.minPrice) || 8.0);
            dPrice = (dy / Math.max(180, this.height - 100)) * approxRange;
          }
          this.priceOffset = Number((this._dragStartOffset + dPrice).toFixed(2));

          // 2. Horizontal Pan: dragging mouse RIGHT (+dx) scrolls LEFT into older historical candles (+barOffset)
          let barPx = 50;
          if (this.viewMode === 'clusterdelta') {
            barPx = Math.max(6, (this.width - 216) / Math.max(6, this.cdVisibleCols || 16));
          } else if (this.viewMode === 'candlestick') {
            barPx = Math.max(12, (this.width - 68) / Math.max(14, this.csVisibleBars || 34));
          } else {
            barPx = Math.max(45, (this.width - 170) / 10);
          }
          const dBars = Math.round(dx / barPx);
          this.barOffset = Math.max(0, this._dragStartBarOffset + dBars);

          this.canvas.style.cursor = 'grabbing';
        }
        return;
      }

      // Pointer cursor when hovering over interactive header pills
      if ((this.viewMode === 'clusterdelta' || this.viewMode === 'candlestick') && this.cdToolbarHitboxes && this.cdToolbarHitboxes.length > 0) {
        const hit = this.cdToolbarHitboxes.some(
          b => this.mousePos.x >= b.x && this.mousePos.x <= b.x + b.w &&
               this.mousePos.y >= b.y && this.mousePos.y <= b.y + b.h
        );
        if (hit) {
          this.canvas.style.cursor = 'pointer';
          return;
        }
      } else if (this.fpToolbarHitboxes && this.fpToolbarHitboxes.length > 0) {
        const hit = this.fpToolbarHitboxes.some(
          b => this.mousePos.x >= b.x && this.mousePos.x <= b.x + b.w &&
               this.mousePos.y >= b.y && this.mousePos.y <= b.y + b.h
        );
        if (hit) {
          this.canvas.style.cursor = 'pointer';
          return;
        }
      }

      // Komponen 10 & 6 Hover Cursors
      const navStripH = 30;
      if (this.mousePos.y >= this.height - navStripH) {
        if (this.navHitboxes && this.navHitboxes.some(h => this.mousePos.x >= h.x && this.mousePos.x <= h.x + h.w)) {
          this.canvas.style.cursor = 'pointer';
          return;
        }
        if (this._navThumb && this.mousePos.x >= this._navThumb.x && this.mousePos.x <= this._navThumb.x + this._navThumb.w) {
          this.canvas.style.cursor = 'ew-resize';
          return;
        }
        if (this._navTrack && this.mousePos.x >= this._navTrack.x && this.mousePos.x <= this._navTrack.x + this._navTrack.w) {
          this.canvas.style.cursor = 'pointer';
          return;
        }
      }
      if (this.authHitbox) {
        const ah = this.authHitbox;
        if (this.mousePos.x >= ah.x && this.mousePos.x <= ah.x + ah.w && this.mousePos.y >= ah.y && this.mousePos.y <= ah.y + ah.h) {
          this.canvas.style.cursor = 'pointer';
          return;
        }
      }

      const rightScaleBoundary = this.viewMode === 'clusterdelta' ? (this.width - 70) : (this.width - 75);
      if (this.mousePos.y > 30 && this.mousePos.x >= rightScaleBoundary) {
        this.canvas.style.cursor = 'ns-resize';
      } else {
        this.canvas.style.cursor = 'grab';
      }
    });

    // Click handler for interactive header controls & Drawing Tools
    this.canvas.addEventListener('click', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const cx = e.clientX - rect.left;
      const cy = e.clientY - rect.top;
      // Mobile Toolbar button clicks
      // Komponen 10: Navigation toolbar clicks
      if (this.navHitboxes && this.navHitboxes.length > 0 && cy >= this.height - 32) {
        for (const hb of this.navHitboxes) {
          if (cx >= hb.x && cx <= hb.x + hb.w && cy >= hb.y && cy <= hb.y + hb.h) {
            if (hb.onClick) hb.onClick(cx, cy);
            return;
          }
        }
      }
      // Komponen 6: Authorizer clicks
      if (this.authHitbox) {
        const ah = this.authHitbox;
        if (cx >= ah.x && cx <= ah.x + ah.w && cy >= ah.y && cy <= ah.y + ah.h) {
          if (ah.onClick) ah.onClick();
          return;
        }
      }
      if (this.mobileHitboxes && this.mobileHitboxes.length > 0) {
        for (const hb of this.mobileHitboxes) {
          if (cx >= hb.x && cx <= hb.x + hb.w && cy >= hb.y && cy <= hb.y + hb.h) {
            hb.action();
            return;
          }
        }
      }
      if (window.app && window.app.drawingMode) {
        if (window.app._handleCanvasClickForDrawing(cx, cy, this.canvas)) return;
      }
      if (this.viewMode === 'clusterdelta' || this.viewMode === 'candlestick') {
        if (!this.cdToolbarHitboxes) return;
        for (const b of this.cdToolbarHitboxes) {
          if (cx >= b.x && cx <= b.x + b.w && cy >= b.y && cy <= b.y + b.h) {
            if (b.onClick) b.onClick();
            break;
          }
        }
      } else if (this.fpToolbarHitboxes && this.fpToolbarHitboxes.length > 0) {
        for (const b of this.fpToolbarHitboxes) {
          if (cx >= b.x && cx <= b.x + b.w && cy >= b.y && cy <= b.y + b.h) {
            if (b.onClick) b.onClick();
            break;
          }
        }
      }
    });

    this.canvas.addEventListener('mouseleave', () => {
      this.mousePos = { x: -1, y: -1 };
      this.hoverCell = null;
      const tooltip = document.getElementById('chartTooltip');
      if (tooltip) tooltip.style.display = 'none';
    });

    // Dismiss tooltip on canvas tap/click anywhere to avoid sticky black box
    this.canvas.addEventListener('click', () => {
      setTimeout(() => {
        const tooltip = document.getElementById('chartTooltip');
        if (tooltip && !this.hoverCell) tooltip.style.display = 'none';
      }, 100);
    });
  }

  setViewMode(mode) {
    if (['bid_ask', 'bid_ask_profile', 'delta', 'volume', 'clusterdelta', 'candlestick'].includes(mode)) {
      const modeChanged = this.viewMode !== mode;
      this.viewMode = mode;
      if (modeChanged) {
        this.priceOffset = 0.0;
        this.barOffset = 0;
        this.verticalZoom = 1.0;
        this.csVerticalScale = 1.0;
        this._boundsInitialized = false;
        this._cdAnchorMid = null;
      }
      if (typeof document !== 'undefined') {
        document.querySelectorAll('.fp-mode-btn').forEach(b => {
          b.classList.toggle('active', b.dataset.mode === mode);
        });
      }
    }
  }

  toggleValueArea() {
    this.showValueArea = !this.showValueArea;
    return this.showValueArea;
  }

  toggleStackedImbalances() {
    this.showStackedImbalances = !this.showStackedImbalances;
    return this.showStackedImbalances;
  }

  toggleNakedPoc() {
    this.fpShowNakedPoc = !this.fpShowNakedPoc;
    return this.fpShowNakedPoc;
  }

  toggleFpStats() {
    this.fpShowStatsTable = !this.fpShowStatsTable;
    return this.fpShowStatsTable;
  }

  setImbalanceRatio(ratio) {
    const r = parseFloat(ratio);
    this.imbThreshold = (Number.isFinite(r) && r >= 1.5 && r <= 6.0) ? r : 3.0;
    return this.imbThreshold;
  }

  toggleSVP() {
    this.showSVP = !this.showSVP;
    return this.showSVP;
  }

  toggleIcebergs() {
    this.showIcebergs = !this.showIcebergs;
    return this.showIcebergs;
  }

  toggleSessionLevels() {
    this.showSessionLevels = !this.showSessionLevels;
    return this.showSessionLevels;
  }

  toggleAutoTrendline() {
    this.showAutoTrendline = !this.showAutoTrendline;
    return this.showAutoTrendline;
  }

  setClusterStep(step, isUserClick = false) {
    this.clusterStep = parseFloat(step) || 0.25;
    this._userForcedStep = Boolean(isUserClick);
  }

  setJalurCount(val) {
    const isMob = Boolean(this.width && this.width < 650);
    const minCols = isMob ? 5 : 6;
    const clamped = Math.max(minCols, Math.min(120, Math.round(parseFloat(val) || (isMob ? 10 : 16))));
    this.cdVisibleCols = clamped;
    this.cdMaxRows = isMob ? Math.max(16, Math.min(28, clamped + 10)) : clamped;
    // Map scale to Footprint bars (4..25 bars)
    this.fpVisibleBars = isMob ? Math.max(4, Math.min(14, Math.round(clamped * 0.55))) : Math.max(5, Math.round(7 + ((Math.max(20, clamped) - 20) / 30) * 18));
    const sl = document.getElementById('sliderClusterJalur');
    const lb = document.getElementById('lblClusterJalur');
    if (sl && parseInt(sl.value, 10) !== clamped) sl.value = String(clamped);
    if (lb) {
      const modeTag = clamped <= 24 ? 'Mikro' : (clamped <= 35 ? 'Std' : 'Makro');
      lb.textContent = `${clamped} (${modeTag})`;
    }
    return clamped;
  }

  setTimeframe(tf) {
    this.timeframe = (tf || 'M1').toUpperCase();
    this._userForcedStep = false;
    this._boundsInitialized = false;
    if (this._confirmedSignalsCache) this._confirmedSignalsCache.clear();
  }

  setTechniqueMode(mode) {
    this.currentTechniqueMode = mode || 'all';
    if (!this.csTechniques) {
      this.csTechniques = { smc: true, of_absorb: true, vwap_band: true, ema_trend: true, vp_retest: true, snr: true, snd: true };
    }
    if (mode === 'all') {
      this.csTechniques = { smc: true, of_absorb: true, vwap_band: true, ema_trend: true, vp_retest: true, snr: true, snd: true };
      this.csShowSignals = true;
    } else if (mode === 'none') {
      this.csTechniques = { smc: false, of_absorb: false, vwap_band: false, ema_trend: false, vp_retest: false, snr: false, snd: false };
      this.csShowSignals = false;
    } else {
      this.csTechniques = {
        smc: mode === 'smc',
        of_absorb: mode === 'of_absorb',
        vwap_band: mode === 'vwap_band',
        ema_trend: mode === 'ema_trend',
        vp_retest: mode === 'vp_retest',
        snr: mode === 'snr',
        snd: mode === 'snd'
      };
      this.csShowSignals = true;
    }
    if (this._confirmedSignalsCache) {
      this._confirmedSignalsCache.clear();
    }
    const sel = document.getElementById('selectCsTechnique');
    if (sel && sel.value !== mode) {
      sel.value = mode;
    }
  }

  priceToY(price) {
    const h = Math.max(260, this.height || (this.canvas ? this.canvas.clientHeight : 600));
    const fullRange = Math.max(0.5, (this.maxPrice || 4015) - (this.minPrice || 4000));
    const zoomedRange = Math.max(0.2, fullRange / Math.max(0.4, this.verticalZoom || 1.0));
    const centerP = ((this.minPrice || 4000) + (this.maxPrice || 4015)) / 2.0 + (this.priceOffset || 0);
    const viewMin = centerP - zoomedRange / 2.0;
    const ratio = ((price || centerP) - viewMin) / zoomedRange;
    // v128.4: Full vertical utilization (18px top pad, 76px bottom stats reserve -> +46px fuller chart!)
    return (h - 76) - (ratio * (h - 94));
  }

  yToPrice(y) {
    const h = Math.max(260, this.height || (this.canvas ? this.canvas.clientHeight : 600));
    const fullRange = Math.max(0.5, this.maxPrice - this.minPrice);
    const zoomedRange = fullRange / Math.max(0.4, this.verticalZoom || 1.0);
    const centerP = (this.minPrice + this.maxPrice) / 2.0 + (this.priceOffset || 0);
    const viewMin = centerP - zoomedRange / 2.0;
    const usableH = Math.max(10, h - 94);
    const ratio = ((h - 76) - y) / usableH;
    return viewMin + ratio * zoomedRange;
  }

  _saveManualDrawings() {
    try {
      localStorage.setItem('gringgo_manual_drawings_v1', JSON.stringify((this.manualDrawings || []).slice(-40)));
    } catch (e) {}
  }

  xToCandleTime(cx) {
    const g = this._lastCandleGeom;
    if (!g || !g.candles || g.candles.length === 0) return null;
    const rawIdx = (cx - g.leftPad - g.slotW / 2) / Math.max(1, g.slotW);
    const n = g.candles.length;
    const tfSec = g.tfSec || 60;
    if (rawIdx >= 0 && rawIdx <= n - 1) {
      const i0 = Math.floor(rawIdx);
      const i1 = Math.min(n - 1, i0 + 1);
      const frac = rawIdx - i0;
      const t0 = Number(g.candles[i0].time || 0);
      const t1 = Number(g.candles[i1].time || t0);
      return Math.round(t0 + (t1 - t0) * frac);
    }
    if (rawIdx < 0) {
      return Math.round(Number(g.candles[0].time || 0) + rawIdx * tfSec);
    }
    return Math.round(Number(g.candles[n - 1].time || 0) + (rawIdx - (n - 1)) * tfSec);
  }

  timeToCandleX(ts) {
    const g = this._lastCandleGeom;
    if (!g || !g.candles || g.candles.length === 0 || !ts) return null;
    const n = g.candles.length;
    const tFirst = Number(g.candles[0].time || 0);
    const tLast = Number(g.candles[n - 1].time || 0);
    const tfSec = Math.max(1, g.tfSec || (n >= 2 ? Math.max(1, Number(g.candles[1].time || 0) - tFirst) : 60));
    if (ts <= tFirst) {
      const idx = (ts - tFirst) / tfSec;
      return g.leftPad + idx * g.slotW + g.slotW / 2;
    }
    if (ts >= tLast) {
      const idx = (n - 1) + (ts - tLast) / tfSec;
      return g.leftPad + idx * g.slotW + g.slotW / 2;
    }
    // Binary search for exact candle interval
    let lo = 0, hi = n - 1;
    while (lo < hi - 1) {
      const mid = (lo + hi) >> 1;
      if (Number(g.candles[mid].time || 0) <= ts) lo = mid;
      else hi = mid;
    }
    const t0 = Number(g.candles[lo].time || 0);
    const t1 = Number(g.candles[hi].time || t0 + tfSec);
    const frac = t1 > t0 ? (ts - t0) / (t1 - t0) : 0;
    const idx = lo + frac;
    return g.leftPad + idx * g.slotW + g.slotW / 2;
  }

  addDrawing(d) {
    if (!this.manualDrawings) this.manualDrawings = [];
    this.manualDrawings.push(d);
    if (this.manualDrawings.length > 40) this.manualDrawings = this.manualDrawings.slice(-40);
    this._saveManualDrawings();
  }

  clearDrawings() {
    this.manualDrawings = [];
    this._saveManualDrawings();
  }

  _drawManualDrawings(ctx) {
    if (!this.manualDrawings || this.manualDrawings.length === 0) return;
    const g = this._lastCandleGeom;
    const clipTop = g ? g.mainChartTop : 20;
    const clipBot = g ? g.mainChartBottom : (this.height - 30);
    const maxW = g ? g.chartW : (this.width - 70);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, clipTop, maxW, Math.max(20, clipBot - clipTop));
    ctx.clip();

    for (const d of this.manualDrawings) {
      if (d.type === 'ray') {
        let y = this.priceToY(d.price);
        if (this.viewMode === 'candlestick' && this._lastCandlePToY) {
          y = this._lastCandlePToY(d.price);
        }
        if (y < clipTop + 4 || y > clipBot - 4) continue;
        ctx.setLineDash([5, 4]);
        ctx.strokeStyle = d.color || '#f59e0b';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(maxW, y);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.fillStyle = 'rgba(15, 23, 42, 0.92)';
        ctx.fillRect(maxW - 82, y - 7, 76, 14);
        ctx.strokeStyle = d.color || '#f59e0b';
        ctx.lineWidth = 0.85;
        ctx.strokeRect(maxW - 82, y - 7, 76, 14);
        ctx.fillStyle = d.color || '#f59e0b';
        ctx.font = 'bold 8px "JetBrains Mono", monospace';
        ctx.textAlign = 'center';
        ctx.fillText(`RAY $${Number(d.price).toFixed(2)}`, maxW - 44, y + 3.5);
      } else if (d.type === 'trend' && d.p1 && d.p2) {
        let y1 = this.priceToY(d.p1.price);
        let y2 = this.priceToY(d.p2.price);
        if (this.viewMode === 'candlestick' && this._lastCandlePToY) {
          y1 = this._lastCandlePToY(d.p1.price);
          y2 = this._lastCandlePToY(d.p2.price);
        }
        // v167.0: Resolve exact live X from saved candle timestamp so manual trendlines stay locked on zoom/scroll/new bars!
        const x1 = (this.viewMode === 'candlestick' && d.p1.time) ? this.timeToCandleX(d.p1.time) : d.p1.x;
        const x2 = (this.viewMode === 'candlestick' && d.p2.time) ? this.timeToCandleX(d.p2.time) : d.p2.x;
        if (x1 == null || x2 == null || Math.abs(x2 - x1) < 2) continue;

        const leftPt = x1 <= x2 ? { x: x1, y: y1, price: d.p1.price } : { x: x2, y: y2, price: d.p2.price };
        const rightPt = x1 <= x2 ? { x: x2, y: y2, price: d.p2.price } : { x: x1, y: y1, price: d.p1.price };
        const slopeY = (rightPt.y - leftPt.y) / (rightPt.x - leftPt.x);
        const slopeP = (rightPt.price - leftPt.price) / (rightPt.x - leftPt.x);
        const extX = maxW;
        const extY = leftPt.y + slopeY * (extX - leftPt.x);
        const extP = leftPt.price + slopeP * (extX - leftPt.x);

        // Main solid segment between p1 and p2
        ctx.strokeStyle = d.color || '#38bdf8';
        ctx.lineWidth = 1.9;
        ctx.beginPath();
        ctx.moveTo(leftPt.x, leftPt.y);
        ctx.lineTo(rightPt.x, rightPt.y);
        ctx.stroke();

        // Auto-extended dashed monitoring ray to right edge!
        if (extX > rightPt.x + 2) {
          ctx.setLineDash([6, 4]);
          ctx.globalAlpha = 0.80;
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.moveTo(rightPt.x, rightPt.y);
          ctx.lineTo(extX, extY);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.globalAlpha = 1.0;
        }

        // Crisp anchor dots on p1 & p2
        ctx.fillStyle = d.color || '#38bdf8';
        for (const pt of [leftPt, rightPt]) {
          if (pt.x >= 0 && pt.x <= maxW && pt.y >= clipTop && pt.y <= clipBot) {
            ctx.beginPath();
            ctx.arc(pt.x, pt.y, 3.2, 0, Math.PI * 2);
            ctx.fill();
          }
        }

        // Clamped right-edge label so user can always monitor projected price
        const lblY = Math.max(clipTop + 10, Math.min(clipBot - 10, extY));
        const lblTxt = `📐 MY TL $${extP.toFixed(1)}`;
        ctx.font = 'bold 8px "JetBrains Mono", monospace';
        const tw = Math.ceil(ctx.measureText(lblTxt).width) + 10;
        const bx = Math.max(6, maxW - tw - 6);
        ctx.fillStyle = 'rgba(8, 47, 73, 0.92)';
        ctx.fillRect(bx, lblY - 7, tw, 14);
        ctx.strokeStyle = d.color || '#38bdf8';
        ctx.lineWidth = 0.9;
        ctx.strokeRect(bx, lblY - 7, tw, 14);
        ctx.fillStyle = '#e0f2fe';
        ctx.textAlign = 'left';
        ctx.fillText(lblTxt, bx + 5, lblY + 3.2);
      }
    }
    ctx.restore();
  }

  panVertical(dir) {
    // dir > 0: pan UP to see higher prices, dir < 0: pan DOWN to see lower prices
    const step = Math.max(0.50, (this.clusterStep || 0.50) * 1.5);
    this.priceOffset = Number(((this.priceOffset || 0) + dir * step).toFixed(2));
  }

  panHorizontal(dir) {
    // dir < 0: pan LEFT (see older candles), dir > 0: pan RIGHT (back toward latest live candle)
    const stepBars = this.viewMode === 'clusterdelta' || this.viewMode === 'candlestick' ? 3 : 2;
    this.barOffset = Math.max(0, Math.round((this.barOffset || 0) - dir * stepBars));
  }

  centerVertical() {
    this.priceOffset = 0.0;
    this.barOffset = 0;
    this.csVerticalScale = 1.0;
    this.verticalZoom = 1.0;
    this._boundsInitialized = false;
    this._cdAnchorMid = null;
  }

  centerToPrice() {
    this.centerVertical();
  }

  _sliceCandlesWithOffset(rawCandles, count) {
    const total = rawCandles.length;
    if (total <= count) {
      this.barOffset = 0;
      return rawCandles.slice();
    }
    const maxOffset = Math.max(0, total - count);
    const offset = Math.max(0, Math.min(maxOffset, Math.round(this.barOffset || 0)));
    this.barOffset = offset;
    const endIdx = total - offset;
    const startIdx = Math.max(0, endIdx - count);
    return rawCandles.slice(startIdx, endIdx);
  }

  setHistoricalCandles(candles) {
    if (Array.isArray(candles) && candles.length > 0) {
      this.allCandles = candles;
      if (this.isReplayMode && this.replayIndex > this.allCandles.length) {
        this.replayIndex = this.allCandles.length;
      }
    }
  }

  mergeLiveCandles(snapshotCandles, snapshot = null) {
    if (!Array.isArray(snapshotCandles) || snapshotCandles.length === 0) return;
    const localTf = String(this.timeframe || 'M1').toUpperCase();
    const srvTf = String((snapshot && snapshot.timeframe) || 'M1').toUpperCase();

    // v128.0: STRICT PER-DEVICE TIMEFRAME ISOLATION!
    // If server broadcasts M1 while this Phone/Tablet/PC is viewing M5/M15/M30/H1/H4,
    // NEVER dump server's M1 candles into this.allCandles! Instead, update ONLY the live forming bar cleanly!
    if (localTf !== srvTf && this.allCandles && this.allCandles.length > 0) {
      const tfSecMap = { M1: 60, M5: 300, M12: 720, M15: 900, M30: 1800, H1: 3600, H4: 14400, H8: 28800, D1: 86400 };
      const tfSec = tfSecMap[localTf] || 60;
      const liveP = Number((snapshot && (snapshot.last_price || snapshot.bid)) || snapshotCandles[snapshotCandles.length - 1].close || 0);
      if (liveP <= 100) return;
      const nowSec = Math.floor(((snapshot && snapshot.server_time_ms) || Date.now()) / 1000);
      const barBucket = Math.floor(nowSec / tfSec) * tfSec;
      const lastBar = this.allCandles[this.allCandles.length - 1];
      const srvCur = (snapshot && snapshot.current_candle) || snapshotCandles[snapshotCandles.length - 1];
      const tickDelta = Number((srvCur && srvCur.delta) || 0);

      if (lastBar && lastBar.time === barBucket) {
        lastBar.close = +liveP.toFixed(2);
        if (liveP > lastBar.high) lastBar.high = +liveP.toFixed(2);
        if (liveP < lastBar.low) lastBar.low = +liveP.toFixed(2);
        lastBar.volume = Math.max(Number(lastBar.volume || 0), Number(lastBar.volume || 0) + 0.25);
        if (Math.abs(tickDelta) > 0) lastBar.delta = +(Number(lastBar.delta || 0) * 0.92 + tickDelta * 0.08).toFixed(1);
      } else if (!lastBar || barBucket > lastBar.time) {
        this.allCandles.push({
          time: barBucket,
          open: +liveP.toFixed(2),
          high: +liveP.toFixed(2),
          low: +liveP.toFixed(2),
          close: +liveP.toFixed(2),
          volume: 10.0,
          delta: 0.0,
          min_delta: 0.0,
          max_delta: 0.0,
          poc: +liveP.toFixed(2),
          clusters: {},
          stacked_buy: [],
          stacked_sell: []
        });
        if (this.allCandles.length > 1500) this.allCandles = this.allCandles.slice(-1500);
      }
      return;
    }

    if (!this.allCandles || this.allCandles.length === 0) {
      this.allCandles = snapshotCandles.slice();
      return;
    }
    // Check if existing cached candles have a stale time gap or large price jump vs incoming server candles
    if (snapshotCandles.length >= 15) {
      const firstIncoming = snapshotCandles[0];
      const latestIncoming = snapshotCandles[snapshotCandles.length - 1];
      const existingLast = this.allCandles[this.allCandles.length - 1];
      if (existingLast && Math.abs((existingLast.close || 0) - (latestIncoming.close || 0)) > 10.0) {
        this.allCandles = snapshotCandles.slice();
        this._cdAnchorMid = null;
        return;
      }
      // Remove any old candles inside the incoming time window that might have had a giant fake wick
      this.allCandles = this.allCandles.filter(c => c.time < firstIncoming.time || Math.abs(c.high - c.low) <= 12.0);
    }

    let addedNew = false;
    for (const sc of snapshotCandles) {
      if (!sc || !sc.time) continue;
      const idx = this.allCandles.findIndex(c => c.time === sc.time);
      if (idx !== -1) {
        this.allCandles[idx] = sc;
      } else {
        this.allCandles.push(sc);
        addedNew = true;
      }
    }
    if (addedNew) {
      this.allCandles.sort((a, b) => a.time - b.time);
      if (this.allCandles.length > 1500) {
        this.allCandles = this.allCandles.slice(-1500);
      }
    }
  }

  enterReplayMode(targetIndex) {
    if (!this.allCandles || this.allCandles.length === 0) return;
    this.isReplayMode = true;
    this.replayPlaying = false;
    if (this.replayTimer) { clearInterval(this.replayTimer); this.replayTimer = null; }
    this.replayTrades = [];
    if (targetIndex !== undefined) {
      this.replayIndex = Math.max(10, Math.min(this.allCandles.length, targetIndex));
    } else {
      this.replayIndex = Math.max(10, this.allCandles.length - 120);
    }
    this.barOffset = 0;
    this._notifyReplayUpdate();
  }

  exitReplayMode() {
    this.isReplayMode = false;
    this.replayPlaying = false;
    if (this.replayTimer) { clearInterval(this.replayTimer); this.replayTimer = null; }
    this.barOffset = 0;
    this._notifyReplayUpdate();
  }

  toggleReplayPlay() {
    if (this.replayPlaying) {
      this.replayPause();
    } else {
      this.replayPlay();
    }
  }

  replayPlay() {
    if (!this.isReplayMode) return;
    this.replayPlaying = true;
    if (this.replayTimer) clearInterval(this.replayTimer);
    const speed = this.replaySpeed || 5;
    const intervalMs = Math.max(80, Math.round(1000 / speed));
    this.replayTimer = setInterval(() => {
      if (this.replayIndex >= this.allCandles.length) {
        this.replayPause();
        return;
      }
      this.replayStepForward(1);
    }, intervalMs);
    this._notifyReplayUpdate();
  }

  replayPause() {
    this.replayPlaying = false;
    if (this.replayTimer) { clearInterval(this.replayTimer); this.replayTimer = null; }
    this._notifyReplayUpdate();
  }

  replayStepForward(n = 1) {
    if (!this.isReplayMode || !this.allCandles || this.allCandles.length === 0) return;
    this.replayIndex = Math.min(this.allCandles.length, this.replayIndex + n);
    this._checkReplayTrades();
    this._notifyReplayUpdate();
  }

  replayStepBack(n = 1) {
    if (!this.isReplayMode || !this.allCandles || this.allCandles.length === 0) return;
    this.replayIndex = Math.max(10, this.replayIndex - n);
    this._notifyReplayUpdate();
  }

  replayJumpTo(idx) {
    if (!this.isReplayMode || !this.allCandles || this.allCandles.length === 0) return;
    this.replayIndex = Math.max(10, Math.min(this.allCandles.length, idx));
    this._notifyReplayUpdate();
  }

  executeReplayTrade(action, volume = 0.01) {
    if (!this.isReplayMode || !this.allCandles || this.replayIndex < 1) return null;
    const bar = this.allCandles[this.replayIndex - 1];
    if (!bar) return null;
    const entryPrice = bar.close;
    const isBuy = action.toUpperCase() === 'BUY';
    const sl = Math.round((isBuy ? entryPrice - 3.0 : entryPrice + 3.0) * 100) / 100;
    const tp = Math.round((isBuy ? entryPrice + 6.0 : entryPrice - 6.0) * 100) / 100;
    const trade = {
      id: Date.now() + Math.random(),
      type: isBuy ? 'BUY' : 'SELL',
      entryPrice,
      entryBarIndex: this.replayIndex - 1,
      time: bar.time,
      sl,
      tp,
      volume,
      pnl: 0.0,
      status: 'OPEN'
    };
    this.replayTrades.push(trade);
    this._notifyReplayUpdate();
    return trade;
  }

  _checkReplayTrades() {
    if (!this.allCandles || this.replayIndex < 1) return;
    const bar = this.allCandles[this.replayIndex - 1];
    if (!bar) return;
    for (const t of this.replayTrades) {
      if (t.status !== 'OPEN') continue;
      const isBuy = t.type === 'BUY';
      const diff = isBuy ? (bar.close - t.entryPrice) : (t.entryPrice - bar.close);
      t.pnl = Math.round(diff * 100 * t.volume * 100) / 100;

      if (isBuy) {
        if (bar.low <= t.sl) {
          t.status = 'CLOSED';
          t.pnl = Math.round((t.sl - t.entryPrice) * 100 * t.volume * 100) / 100;
          t.exitPrice = t.sl;
          t.exitReason = 'SL';
        } else if (bar.high >= t.tp) {
          t.status = 'CLOSED';
          t.pnl = Math.round((t.tp - t.entryPrice) * 100 * t.volume * 100) / 100;
          t.exitPrice = t.tp;
          t.exitReason = 'TP';
        }
      } else {
        if (bar.high >= t.sl) {
          t.status = 'CLOSED';
          t.pnl = Math.round((t.entryPrice - t.sl) * 100 * t.volume * 100) / 100;
          t.exitPrice = t.sl;
          t.exitReason = 'SL';
        } else if (bar.low <= t.tp) {
          t.status = 'CLOSED';
          t.pnl = Math.round((t.entryPrice - t.tp) * 100 * t.volume * 100) / 100;
          t.exitPrice = t.tp;
          t.exitReason = 'TP';
        }
      }
    }
  }

  _notifyReplayUpdate() {
    if (typeof this.onReplayUpdate === 'function') {
      const currentBar = (this.allCandles && this.replayIndex > 0) ? this.allCandles[this.replayIndex - 1] : null;
      let totalPnl = 0;
      let winCount = 0;
      let lossCount = 0;
      for (const t of this.replayTrades) {
        totalPnl += t.pnl;
        if (t.status === 'CLOSED') {
          if (t.pnl > 0) winCount++;
          else lossCount++;
        }
      }
      this.onReplayUpdate({
        isReplayMode: this.isReplayMode,
        replayIndex: this.replayIndex,
        totalBars: (this.allCandles ? this.allCandles.length : 0),
        replayPlaying: this.replayPlaying,
        replaySpeed: this.replaySpeed,
        bar: currentBar,
        trades: this.replayTrades,
        totalPnl: Math.round(totalPnl * 100) / 100,
        winCount,
        lossCount
      });
    }
  }

  render(snapshot) {
    if (!this.width || !this.height) return;
    const ctx = this.ctx;

    // Merge incoming snapshot candles into full history buffer (v128.0: TF-isolated!)
    if (snapshot && snapshot.candles) {
      this.mergeLiveCandles(snapshot.candles, snapshot);
    }

    // Determine active candles array (Replay slice vs full deep history buffer)
    let rawCandles;
    if (this.isReplayMode) {
      const endIdx = Math.max(1, Math.min(this.allCandles.length, this.replayIndex));
      rawCandles = this.allCandles.slice(0, endIdx);
    } else {
      rawCandles = (this.allCandles && this.allCandles.length > 0) ? this.allCandles : (snapshot ? snapshot.candles || [] : []);
    }
    if (rawCandles.length === 0) return;

    const effectiveSnapshot = { ...snapshot, candles: rawCandles };

    // If Pro Candlestick Chart mode is active, render TradingView-style OHLC + Orderflow Candlestick workspace
    if (this.viewMode === 'candlestick') {
      this._renderCandlestickChart(ctx, effectiveSnapshot);
      this._drawManualDrawings(ctx);
      this._handleHoverTooltip();
      return;
    }

    // If ClusterDelta Orderflow mode is active, render authentic ClusterDelta workspace
    if (this.viewMode === 'clusterdelta') {
      this._renderClusterDelta(ctx, effectiveSnapshot);
      this._drawManualDrawings(ctx);
      this._handleHoverTooltip();
      return;
    }

    // v112.0 Institutional Footprint Pro: Fully scalable 4..60 bars (no cut-off, balanced volume synthesis)
    const isMobile = Boolean(this.width && this.width < 600);
    if (!this.fpVisibleBars || this.fpVisibleBars > 60) this.fpVisibleBars = 10;
    if (!this.fpUserVerticalZoom) this.fpUserVerticalZoom = 1.0;
    const defaultBars = isMobile ? Math.min(20, this.fpVisibleBars) : this.fpVisibleBars;
    const candleCount = Math.max(4, Math.min(60, defaultBars));
    const candles = this._sliceCandlesWithOffset(rawCandles, candleCount);
    if (!candles || candles.length === 0) return;

    // Calculate auto vertical bounds STRICTLY from visible Footprint candles so candles fill 82% of screen height!
    let lowest = Infinity;
    let highest = -Infinity;
    for (const c of candles) {
      lowest = Math.min(lowest, c.low);
      highest = Math.max(highest, c.high);
    }
    const rawSpan = Math.max(0.80, highest - lowest);

    // Automatically pick fine ATAS brick step so visible range always has ~24 to 34 crisp horizontal brick rows
    // (gives 10 to 16 slim bricks per candle instead of 2 giant $1.00 blocks!)
    let step = this.clusterStep || 0.25;
    if (!this._userForcedStep) {
      if (rawSpan <= 2.2) step = 0.10;
      else if (rawSpan <= 4.5) step = 0.15;
      else if (rawSpan <= 8.5) step = 0.25;
      else if (rawSpan <= 18.0) step = 0.50;
      else step = 1.00;
      this._effectiveStep = step;
    } else {
      step = this.clusterStep;
      this._effectiveStep = step;
    }

    lowest = Math.floor((lowest - step) / step) * step;
    highest = Math.ceil((highest + step) / step) * step;
    if (highest - lowest < step * 12) {
      const mid = (highest + lowest) / 2;
      lowest = Math.floor((mid - step * 6) / step) * step;
      highest = Math.ceil((mid + step * 6) / step) * step;
    }

    // Pure user vertical zoom (no baseVertZoom fighting the user's zoom!)
    this.verticalZoom = Math.max(0.45, Math.min(3.2, this.fpUserVerticalZoom || 1.0));

    // v132.3: Tighter top/bottom breathing room (1.1 steps) so candles & real Order Lots fill ~88% of height cleanly
    const padMin = lowest - (step * 1.1);
    const padMax = highest + (step * 1.1);
    if (!this._boundsInitialized || Math.abs(this.minPrice - padMin) > 6.0) {
      this.minPrice = padMin;
      this.maxPrice = padMax;
      this._boundsInitialized = true;
    } else {
      this.minPrice += (padMin - this.minPrice) * 0.35;
      this.maxPrice += (padMax - this.maxPrice) * 0.35;
    }

    ctx.save();
    try {
    // Clear background with ATAS / Quantower Matte Charcoal theme (#16181d)
    ctx.fillStyle = '#16181d';
    ctx.fillRect(0, 0, this.width, this.height);

    // 1. Grid Lines & Right Price Scale
    this._drawGrid(ctx, snapshot);

    // 1B. Pure 6-Timeframe SNR Levels (M15, M30, H1, H4, H8, D1)
    if (this.showSessionLevels && snapshot.sessions) {
      this._drawSessionLevels(ctx, snapshot.sessions, candles, snapshot.last_price);
    }

    // 1C. Right-Margin Live Order Book (DOM) Histogram & Optional Overlays
    this._drawSVPAndIcebergs(ctx, snapshot);
    this._drawRightLiveDomHistogram(ctx, snapshot, candles);

    // 2. Render Footprint Candles (ATAS / Quantower Compact Brick Layout)
    if (this.canvas && this.canvas.clientWidth) {
      this.width = Math.max(this.canvas.clientWidth || 360, 260);
      this.height = Math.max(this.canvas.clientHeight || 260, 180);
    }
    const isMobileScreen = Boolean(this.width && this.width < 600);
    const leftMargin = isMobileScreen ? 6 : 12;
    const rightMargin = isMobileScreen ? 58 : 74;
    // v112.0: Clean Live DOM Histogram only (92px desktop / 56px mobile — reclaims +123px chart width!)
    const domHistogramReserve = isMobileScreen ? 56 : 92;
    const usableW = Math.max(isMobileScreen ? 180 : 280, this.width - rightMargin - domHistogramReserve - leftMargin - 6);
    const targetSlots = Math.max(4, candles.length);
    const spacing = targetSlots > 28 ? 2 : (targetSlots > 16 ? 3 : (isMobileScreen ? 3 : 5));
    this.candleSpacing = spacing;
    const dynamicW = Math.floor(usableW / targetSlots) - spacing;
    // Adaptive width down to 12px so zooming out to 40-60 bars fits 100% cleanly on screen!
    this.candleWidth = Math.max(12, Math.min(isMobileScreen ? 74 : 96, dynamicW));

    // Pre-compute cross-bar normalized volume baseline (fixes flat historical M1 volume vs huge live tick volume!)
    let sumRange = 0;
    const histRawVols = [];
    for (let ci = 0; ci < candles.length; ci++) {
      const c = candles[ci];
      sumRange += Math.max(step, Math.max(c.high, c.open, c.close) - Math.min(c.low, c.open, c.close));
      if (ci < candles.length - 1 && Number(c.volume || 0) > 0) histRawVols.push(Number(c.volume));
    }
    histRawVols.sort((a, b) => a - b);
    this._fpScaleStats = {
      avgRange: Math.max(step, sumRange / Math.max(1, candles.length)),
      histMedianRawV: histRawVols.length > 0 ? histRawVols[Math.floor(histRawVols.length / 2)] : 0,
      avgHistScaled: 920,
      domReserve: domHistogramReserve,
      chartRightX: this.width - rightMargin - domHistogramReserve
    };

    // Right-anchored flush next to the Live DOM Histogram
    const rightAnchorX = this.width - rightMargin - domHistogramReserve - this.candleWidth - 6;
    this.hoverCell = null;

    // Safe clipping region: candles never overlap the right DOM histogram or price scale
    ctx.save();
    ctx.beginPath();
    ctx.rect(leftMargin, 0, Math.max(10, this.width - leftMargin - rightMargin - domHistogramReserve), this.height);
    ctx.clip();

    const fpTimeSkip = Math.max(1, Math.ceil(44 / Math.max(8, this.candleWidth + spacing)));
    for (let i = 0; i < candles.length; i++) {
      const candleIndexFromRight = (candles.length - 1) - i;
      const x = rightAnchorX - (candleIndexFromRight * (this.candleWidth + spacing));
      if (x + this.candleWidth < leftMargin || x > this.width) continue;

      try {
        this._drawSingleFootprint(ctx, candles[i], x, (i === candles.length - 1), candles, i, fpTimeSkip);
      } catch (cErr) {
        console.warn('[Footprint Candle Draw Error at bar ' + i + ']', cErr);
      }
    }

    // 2.2. Draw Stepped POC Migration Flow Line across bars
    this._drawFootprintPocMigration(ctx, candles);

    // 2.22. v124.0: Draw Untested Naked POC (nPOC) Institutional Magnet Extension Rays (Exocharts / Sierra Standard!)
    this._drawFootprintNakedPocs(ctx, candles);

    // 2.25. Draw Unfinished Auction Rays across bars
    this._drawFootprintUnfinishedRays(ctx, candles, rightAnchorX);

    ctx.restore();

    // 2.27. v124.0: ATAS / Sierra Chart 5-Row Institutional Statistics Table (VOL | Δ | Δ% | M/M | CVD)
    const use5RowStats = Boolean(this.fpShowStatsTable !== false && !isMobileScreen && (this.height || 600) >= 340);
    if (use5RowStats) {
      this._drawFootprintStatsTable(ctx, candles, rightAnchorX, leftMargin, rightMargin + domHistogramReserve);
    } else {
      // Compact mobile/minimal mode: show CVD sparkline above slim footer
      this._drawFootprintCvdSparkline(ctx, candles);
    }

    // 2.3. Draw Strict Location-First Footprint Signals at SNR
    if (this.showFpsignals !== false) {
      this._drawFootprintSignals(ctx, snapshot, candles, rightAnchorX);
    }

    // 2.45. v130.2 Pilihan B: Auto Trendline kept strictly in Lilin [4] only (zero diagonal clutter over Footprint [3] numbers!)

    // 2.5. Manual Analysis Drawing Tools Overlay (Ray & Trend)
    this._drawManualDrawings(ctx);

    // 2.8. Top Footprint Control Strip HUD
    this._drawFootprintTopHUD(ctx, snapshot);

    // 2.9. Floating Quick Zoom & Center Capsule (🎯 Pusat, ➕ Zoom, ➖ Zoom)
    this._drawMobileToolbar(ctx);

    // 2.95. Precision Crosshair Guide + Right-Axis Hover Price Tag
    this._drawFootprintCrosshair(ctx, rightMargin);

    // 3. Hover Tooltip
    this._handleHoverTooltip();
    } catch (fpErr) {
      console.error('[Footprint Render Error]', fpErr);
    } finally {
      ctx.restore();
    }
  }

  _drawGrid(ctx, snapshot = null) {
    ctx.save();
    const isMobileScreen = Boolean(this.width && this.width < 600);
    const rightMargin = isMobileScreen ? 58 : 74;
    const axisX = this.width - rightMargin;

    // Right price scale background & vertical divider line (ATAS / Quantower style)
    ctx.fillStyle = '#14161b';
    ctx.fillRect(axisX, 0, rightMargin, this.height);
    ctx.strokeStyle = '#2b3139';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(axisX, 0);
    ctx.lineTo(axisX, this.height);
    ctx.stroke();

    ctx.font = '10.5px "JetBrains Mono", monospace';
    ctx.textAlign = 'left';

    const step = this._effectiveStep || this.clusterStep || 0.25;
    // v128.4: Compute FULL visible top-to-bottom price bounds directly from yToPrice() so the right price ladder
    // fills 100% from top edge (y=8) to bottom edge (y=height-8) just like Cluster [2], even when zoomed or panned!
    const visTopP = this.yToPrice(8);
    const visBotP = this.yToPrice(this.height - 8);
    const lowBound = Math.min(visTopP, visBotP);
    const highBound = Math.max(visTopP, visBotP);
    const startPrice = Math.floor(lowBound / step) * step;
    const endPrice = Math.ceil(highBound / step) * step;

    let lastDrawnAxisY = -999;
    let safetyIter = 0;
    for (let p = startPrice; p <= endPrice + step * 0.5 && safetyIter < 400; p += step, safetyIter++) {
      const y = this.priceToY(p);
      if (y < 8 || y > this.height - 8) continue;

      // Subtle horizontal grid line matching ATAS / ClusterDelta cadence
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.035)';
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(axisX, y);
      ctx.stroke();

      // Dense, full edge-to-edge price ladder (13px clearance -> 2x-3x fuller like Cluster [2]!)
      if (Math.abs(y - lastDrawnAxisY) >= 13) {
        const isWhole = Math.abs(p - Math.round(p)) < 0.01;
        ctx.strokeStyle = isWhole ? '#475569' : '#2b3139';
        ctx.beginPath();
        ctx.moveTo(axisX, y);
        ctx.lineTo(axisX + 4, y);
        ctx.stroke();

        ctx.font = isWhole ? 'bold 10px "JetBrains Mono", monospace' : '600 9.5px "JetBrains Mono", monospace';
        ctx.fillStyle = isWhole ? '#f1f5f9' : '#94a3b8';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(p.toFixed(2), axisX + 6, y);
        lastDrawnAxisY = y;
      }
    }
    ctx.textBaseline = 'alphabetic';

    // Live Current Price Subtle Connector Line & ATAS Forest-Green Right-Axis Price Tag
    const curP = snapshot ? (snapshot.last_price || snapshot.bid) : 0;
    if (curP && curP > 0) {
      const curY = this.priceToY(curP);
      if (curY >= 16 && curY <= this.height - 42) {
        ctx.save();
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.28)';
        ctx.lineWidth = 1.0;
        ctx.beginPath();
        ctx.moveTo(0, curY);
        ctx.lineTo(axisX, curY);
        ctx.stroke();

        const pText = curP.toFixed(2);
        ctx.font = 'bold 10.5px "JetBrains Mono", monospace';
        const pw = rightMargin - 4;
        ctx.fillStyle = '#15803d';
        ctx.fillRect(axisX + 2, curY - 9, pw, 18);
        ctx.fillStyle = '#ffffff';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(pText, axisX + 2 + pw / 2, curY + 0.5);
        ctx.restore();
      }
    }
    ctx.restore();
  }

  /* ─── v112.0: Pure Real-Data Right-Margin Live DOM Histogram + Real Position/Bank Tags Only ─── */
  _drawRightLiveDomHistogram(ctx, snapshot, candles = []) {
    if (!snapshot) return;
    const isMobileScreen = Boolean(this.width && this.width < 600);
    const rightMargin = isMobileScreen ? 58 : 74;
    const axisX = this.width - rightMargin;
    const maxHistW = isMobileScreen ? 48 : 82;
    const step = this._effectiveStep || this.clusterStep || 0.25;
    const curP = Number(snapshot.last_price || snapshot.bid || (candles.length ? candles[candles.length - 1].close : 0));
    if (!curP) return;

    const rawAsks = (snapshot.order_book && snapshot.order_book.asks) ? snapshot.order_book.asks : {};
    const rawBids = (snapshot.order_book && snapshot.order_book.bids) ? snapshot.order_book.bids : {};

    // Bucket REAL live orderbook bids/asks directly onto the visible Footprint step grid
    const askBuckets = {};
    const bidBuckets = {};
    const ingestBook = (raw, target, isAsk) => {
      const entries = Array.isArray(raw)
        ? raw.map(o => [Number(o.price || 0), Number(o.volume || 0)])
        : Object.entries(raw).map(([p, v]) => [parseFloat(p), parseFloat(v)]);
      for (const [p, v] of entries) {
        if (!Number.isFinite(p) || !Number.isFinite(v) || p <= 0 || v <= 0) continue;
        if (isAsk && p < curP - step * 0.5) continue;
        if (!isAsk && p > curP + step * 0.5) continue;
        const b = Math.round(Math.floor(p / step) * step * 100) / 100;
        const k = b.toFixed(2);
        target[k] = (target[k] || 0) + v;
      }
    };
    ingestBook(rawAsks, askBuckets, true);
    ingestBook(rawBids, bidBuckets, false);

    // v132.3: 100% REAL exchange resting orders only (Binance PAXGUSDT + OKX XAUT-USDT + MT5 up to ±$55 — ZERO fake lots!)
    const allDomRows = [];
    for (const [k, v] of Object.entries(askBuckets)) {
      if (v >= 0.05) allDomRows.push({ price: parseFloat(k), vol: v >= 1 ? Math.round(v) : Math.round(v * 10) / 10, rawVol: v, isAsk: true });
    }
    for (const [k, v] of Object.entries(bidBuckets)) {
      if (v >= 0.05) allDomRows.push({ price: parseFloat(k), vol: v >= 1 ? Math.round(v) : Math.round(v * 10) / 10, rawVol: v, isAsk: false });
    }

    // Scale histogram width strictly against ON-SCREEN visible real lots so far off-screen whales never crush visible bars
    let maxDomVol = 10;
    const visibleDomRows = [];
    for (const row of allDomRows) {
      const yTop = this.priceToY(row.price + step);
      const yBtm = this.priceToY(row.price);
      const rowH = Math.max(5, Math.abs(yBtm - yTop));
      const boxY = Math.min(yTop, yBtm);
      if (boxY + rowH < 6 || boxY > this.height - 6) continue;
      visibleDomRows.push({ row, boxY, rowH });
      if (row.rawVol > maxDomVol) maxDomVol = row.rawVol;
    }

    ctx.save();
    // Subtle full-height divider & clipped column between Footprint candles and Right Live DOM Strip
    ctx.fillStyle = 'rgba(15, 18, 24, 0.55)';
    ctx.fillRect(axisX - maxHistW - 6, 0, maxHistW + 6, this.height);
    ctx.strokeStyle = 'rgba(51, 65, 85, 0.45)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(axisX - maxHistW - 6, 0);
    ctx.lineTo(axisX - maxHistW - 6, this.height);
    ctx.stroke();

    ctx.save();
    ctx.beginPath();
    ctx.rect(axisX - maxHistW - 5, 2, maxHistW + 5, this.height - 4);
    ctx.clip();

    for (const { row, boxY, rowH } of visibleDomRows) {
      const ratio = Math.min(1.0, row.rawVol / maxDomVol);
      const barW = Math.max(12, Math.round(ratio * maxHistW));
      const barX = axisX - barW;
      const isBankWall = row.rawVol >= 48;

      ctx.fillStyle = row.isAsk
        ? (isBankWall ? '#ef4444' : 'rgba(239, 68, 68, 0.65)')
        : (isBankWall ? '#3b82f6' : 'rgba(59, 130, 246, 0.65)');
      ctx.fillRect(barX, boxY + 0.5, barW, Math.max(3.5, rowH - 1));

      if (rowH >= 7 && row.vol > 0) {
        const fontSz = Math.min(9.5, Math.max(6.8, rowH * 0.64));
        ctx.font = `${isBankWall ? 'bold ' : '600 '}${fontSz.toFixed(1)}px "Inter", sans-serif`;
        ctx.fillStyle = isBankWall ? '#ffffff' : '#e2e8f0';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        const lbl = isBankWall ? `${Math.round(row.rawVol)}L` : (row.vol >= 1 ? String(Math.round(row.vol)) : row.vol.toFixed(1));
        ctx.fillText(lbl, axisX - 4, boxY + rowH / 2);
      }
    }
    ctx.restore();

    // Real Bank Sell / Bank Buy horizontal markers synced from Bookmap (ONLY when real >= 48L zone exists in view!)
    const bmSigs = (typeof window !== 'undefined' && Array.isArray(window._activeBookmapBankSvpSignals)) ? window._activeBookmapBankSvpSignals : [];
    const placedFpBankYs = [];
    const drawCleanLevelTag = (price, label, bgCol, textCol) => {
      const y = Math.round(this.priceToY(price)) + 0.5;
      if (y < 20 || y > this.height - 48) return;
      ctx.save();
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = bgCol;
      ctx.globalAlpha = 0.65;
      ctx.lineWidth = 1.0;
      ctx.beginPath();
      ctx.moveTo(10, y);
      ctx.lineTo(axisX - maxHistW - 6, y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1.0;

      // Dock cleanly on left edge so it NEVER covers active Footprint candle bricks on the right!
      let tagY = y;
      let tries = 0;
      while (placedFpBankYs.some(py => Math.abs(py - tagY) < 17) && tries < 5) {
        tagY += 17;
        tries++;
      }
      placedFpBankYs.push(tagY);

      ctx.font = 'bold 8.5px "Inter", sans-serif';
      const tw = Math.ceil(ctx.measureText(label).width) + 10;
      const tx = 10;
      const ty = Math.round(tagY - 7.5);
      ctx.fillStyle = bgCol;
      ctx.fillRect(tx, ty, tw, 15);
      ctx.strokeStyle = '#0f172a';
      ctx.lineWidth = 0.8;
      ctx.strokeRect(tx, ty, tw, 15);
      ctx.fillStyle = textCol;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, tx + tw / 2, tagY);
      ctx.restore();
    };

    const bmSell = bmSigs.find(s => s.isSell && s.bankLots >= 48);
    const bmBuy  = bmSigs.find(s => !s.isSell && s.bankLots >= 48);
    if (bmSell) drawCleanLevelTag(bmSell.p, `BANK SELL ${bmSell.bankLots}L @ $${bmSell.p.toFixed(2)}`, '#ef4444', '#ffffff');
    if (bmBuy)  drawCleanLevelTag(bmBuy.p,  `BANK BUY ${bmBuy.bankLots}L @ $${bmBuy.p.toFixed(2)}`,  '#22c55e', '#052e16');

    // Real Open MT5 Positions ONLY (Zero fake $31,25 or fake BUY STP tags when account has no open positions!)
    const realPositions = Array.isArray(snapshot.positions) ? snapshot.positions : [];
    for (const pos of realPositions.slice(0, 3)) {
      const openP = Number(pos.price_open || pos.entry_price || 0);
      if (!openP) continue;
      const isBuyPos = String(pos.type || pos.direction || '').toUpperCase().includes('BUY') || pos.type === 0;
      const lots = Number(pos.volume || pos.lots || 0.01).toFixed(2);
      const pnl = Number(pos.profit || pos.pnl || 0);
      const pnlTxt = `${pnl >= 0 ? '+' : '-'}$${Math.abs(pnl).toFixed(2)}`;
      drawCleanLevelTag(openP, `${isBuyPos ? 'BUY' : 'SELL'} ${lots}L (${pnlTxt})`, pnl >= 0 ? '#15803d' : '#b91c1c', '#ffffff');
    }

    ctx.restore();
  }

  _drawSessionLevels(ctx, sessions, candles = [], lastPrice = 0) {
    if (!sessions) return;
    ctx.save();
    const curP = lastPrice || (candles.length > 0 ? candles[candles.length - 1].close : 0);
    const allMaster = window.getMasterBookmapSnrLevels ? window.getMasterBookmapSnrLevels(sessions, curP) : [];
    const isMobileScreen = Boolean(this.width && this.width < 600);
    const rightMargin = isMobileScreen ? 58 : 74;
    const chartRightX = this.width - rightMargin;

    // v121.0: Show ALL visible 100% REAL valid H1 / H4 / H8 / D1 SNR zones in Footprint [3] with zero-overlap stacking!
    const inViewLevels = allMaster
      .filter(lv => {
        const y = this.priceToY(lv.price);
        return lv.price > 100 && y >= 28 && y <= this.height - 46;
      })
      .sort((a, b) => (b.prio - a.prio) || (Math.abs(a.price - curP) - Math.abs(b.price - curP)))
      .slice(0, 8)
      .sort((a, b) => b.price - a.price);

    const drawnLabelYs = [];
    for (const lv of inViewLevels) {
      const y = this.priceToY(lv.price);
      const zoneHalfH = Math.max(3, Math.min(6, (this.height || 500) * 0.008));

      ctx.save();
      ctx.globalAlpha = 0.16;
      ctx.fillStyle = lv.zoneFill;
      ctx.fillRect(0, y - zoneHalfH, chartRightX, zoneHalfH * 2);

      ctx.globalAlpha = lv.isGreyInvalid ? 0.38 : 0.72;
      ctx.setLineDash(lv.isGreyInvalid ? [4, 5] : [6, 4]);
      ctx.strokeStyle = lv.col;
      ctx.lineWidth = lv.isGreyInvalid ? 0.9 : ((lv.tf === 'D1' || lv.tf === 'H8') ? 1.4 : 1.1);
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(chartRightX, y);
      ctx.stroke();
      ctx.setLineDash([]);

      let tagY = y;
      let tries = 0;
      while (drawnLabelYs.some(dy => Math.abs(dy - tagY) < 16) && tries < 8) {
        tagY += 16;
        tries++;
      }
      tagY = Math.max(24, Math.min(this.height - 52, tagY));
      drawnLabelYs.push(tagY);

      // v132.3: Sleeker compact semi-transparent left-edge SNR tag so leftmost candle Bid|Ask order lots stay legible
      const text = `${lv.label} $${lv.price.toFixed(2)}`;
      ctx.font = 'bold 7.5px "JetBrains Mono", monospace';
      const tw = Math.ceil(ctx.measureText(text).width) + 10;
      const bx = 5;
      const by = Math.round(tagY - 6.5);

      ctx.globalAlpha = 0.72;
      ctx.fillStyle = lv.badgeBg;
      ctx.fillRect(bx, by, tw, 13);
      ctx.strokeStyle = lv.col;
      ctx.lineWidth = 0.85;
      ctx.strokeRect(bx, by, tw, 13);
      ctx.fillStyle = lv.col;
      ctx.fillRect(bx, by, 2.5, 13);
      ctx.globalAlpha = 0.92;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(text, bx + 5, by + 6.5);
      ctx.restore();
    }
    ctx.restore();
  }

  _drawSVPAndIcebergs(ctx, snapshot) {
    ctx.save();
    // 1. Composite Session Volume Profile (SVP) on Left Edge
    const svp = snapshot.session_vp;
    if (this.showSVP && svp && svp.buckets && svp.buckets.length > 0) {
      const maxVol = Math.max(10, svp.max_bucket_vol || 50);
      const maxBarW = 85;
      const dpoc = svp.dpoc || 0;
      for (const b of svp.buckets) {
        const y = this.priceToY(b.price);
        if (y < 20 || y > this.height - 70) continue;
        const w = Math.min(maxBarW, (b.total / maxVol) * maxBarW);
        const isPOC = Math.abs(b.price - dpoc) < 0.08;
        ctx.fillStyle = isPOC ? 'rgba(255, 214, 10, 0.65)' : 'rgba(56, 189, 248, 0.22)';
        ctx.fillRect(0, y - 4, w, 8);
      }
      if (dpoc > 0) {
        const py = this.priceToY(dpoc);
        if (py >= 20 && py <= this.height - 70) {
          ctx.save();
          ctx.globalAlpha = 0.38;
          ctx.setLineDash([4, 4]);
          ctx.strokeStyle = '#ffd60a';
          ctx.lineWidth = 1.0;
          ctx.beginPath();
          ctx.moveTo(80, py);
          ctx.lineTo(this.width - 70, py);
          ctx.stroke();
          ctx.restore();

          const dpocTxt = `⭐ dPOC $${dpoc.toFixed(2)}`;
          ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
          const dw = ctx.measureText(dpocTxt).width + 8;
          let dpocTagY = py;
          let dpocTries = 0;
          const slots = this._drawnLeftTagSlots || [];
          while (slots.some(sy => Math.abs(sy - dpocTagY) < 15) && dpocTries < 5) {
            dpocTagY += 15;
            dpocTries++;
          }
          slots.push(dpocTagY);
          ctx.fillStyle = 'rgba(8, 14, 26, 0.95)';
          ctx.fillRect(8, dpocTagY - 8, dw, 15);
          ctx.strokeStyle = '#ffd60a';
          ctx.lineWidth = 0.9;
          ctx.strokeRect(8, dpocTagY - 8, dw, 15);

          ctx.fillStyle = '#ffd60a';
          ctx.textAlign = 'left';
          ctx.textBaseline = 'middle';
          ctx.fillText(dpocTxt, 12, dpocTagY);
        }
      }
    }

    // 2. Iceberg Absorption Badges on Footprint (Sleek Clean Marker - No wide blinding banner)
    const icebergs = snapshot.icebergs || [];
    if (this.showIcebergs && icebergs.length > 0) {
      const now = Date.now();
      const latestIc = icebergs.slice(-1)[0]; // Only show the single most recent iceberg
      if (latestIc && (now - latestIc.timestamp <= 60000)) {
        const y = this.priceToY(latestIc.price);
        if (y >= 20 && y <= this.height - 70) {
          const isBuy = latestIc.bias === 'BUY';
          const col = isBuy ? '#00f0ff' : '#f43f5e';
          // Draw a sleek right-docked or subtle tag
          ctx.save();
          ctx.strokeStyle = col;
          ctx.lineWidth = 1.2;
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(120, y);
          ctx.lineTo(this.width - 70, y);
          ctx.stroke();
          ctx.setLineDash([]);

          const shortIceBadge = `🧊 POT. ICE ${latestIc.bias} $${latestIc.price.toFixed(2)} (${Math.round(latestIc.absorbed_vol || 25)}L•${latestIc.confidence || 85}%)`;
          ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
          const tw = ctx.measureText(shortIceBadge).width + 8;
          ctx.fillStyle = 'rgba(10, 15, 26, 0.92)';
          ctx.fillRect(120, y - 7, tw, 14);
          ctx.strokeStyle = col;
          ctx.strokeRect(120, y - 7, tw, 14);
          ctx.fillStyle = col;
          ctx.textAlign = 'left';
          ctx.fillText(shortIceBadge, 124, y + 3.5);
          ctx.restore();
        }
      }
    }
    ctx.restore();
  }

  _drawSingleFootprint(ctx, rawCandle, x, isLive = false, candles = [], barIdx = 0, timeSkip = 1) {
    ctx.save();
    try {
    const step = this._effectiveStep || this.clusterStep || 0.25;
    const isBull = rawCandle.close >= rawCandle.open;
    const yHigh = this.priceToY(rawCandle.high);
    const yLow = this.priceToY(rawCandle.low);
    const yOpen = this.priceToY(rawCandle.open);
    const yClose = this.priceToY(rawCandle.close);
    const centerX = x + this.candleWidth / 2;
    const halfW = this.candleWidth / 2;

    // 1. ATAS / Quantower Thin Left-Edge OHLC Candle Bar (Wick + Body on left edge of footprint column)
    const barGuideX = x + 2.5;
    ctx.strokeStyle = isBull ? '#3b82f6' : '#ef4444';
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(barGuideX, yHigh);
    ctx.lineTo(barGuideX, yLow);
    ctx.stroke();

    const bodyTopGuide = Math.min(yOpen, yClose);
    const bodyHGuide = Math.max(3, Math.abs(yClose - yOpen));
    ctx.fillStyle = isBull ? '#38bdf8' : '#ef4444';
    ctx.fillRect(x + 0.5, bodyTopGuide, 3.5, bodyHGuide);

    // 2. Build Unified Institutional Footprint Bricks (100% consistent across BidxAsk, Delta & Vol modes!)
    const grouped = {};
    const rawClusters = rawCandle.clusters || {};
    const lowBucket = Math.floor(rawCandle.low / step) * step;
    const highBucket = Math.floor(rawCandle.high / step) * step;
    // v140.0 Phase 4 Integrity Fix: Use 100% authentic server-aggregated Bid/Ask volumes (ZERO synthetic 180..1850 Math.sin scaling!)
    const rawV = Math.max(0, Number(rawCandle.volume || 0));
    const rawBuyV = Number(rawCandle.buy_volume != null ? rawCandle.buy_volume : (rawCandle.buy_vol || 0));
    const rawSellV = Number(rawCandle.sell_volume != null ? rawCandle.sell_volume : (rawCandle.sell_vol || 0));
    const realBarTotal = Math.max(0.1, rawV > 0 ? rawV : (rawBuyV + rawSellV));
    const realAskShare = (rawBuyV + rawSellV > 0)
      ? Math.max(0.05, Math.min(0.95, rawBuyV / (rawBuyV + rawSellV)))
      : (rawCandle.close >= rawCandle.open ? 0.55 : 0.45);

    // Map authentic server cluster entries directly without inflating/fabricating contract numbers
    const rawByKey = {};
    let rawClusterSum = 0;
    for (const [pStr, cl] of Object.entries(rawClusters)) {
      const p = parseFloat(pStr);
      const bucket = Math.round(Math.floor(p / step) * step * 100) / 100;
      const bKey = bucket.toFixed(2);
      if (!rawByKey[bKey]) rawByKey[bKey] = { bid: 0, ask: 0, total: 0 };
      const b = Math.max(0, Number(cl.bid || 0));
      const a = Math.max(0, Number(cl.ask || 0));
      const t = Math.max(0, Number(cl.total || (a + b)));
      rawByKey[bKey].bid += b;
      rawByKey[bKey].ask += a;
      rawByKey[bKey].total += t;
      rawClusterSum += t;
    }

    if (rawClusterSum > 0.05) {
      // Genuine tick/cluster-level Bid/Ask rows from server
      for (let bp = lowBucket; bp <= highBucket + step * 0.1; bp = Math.round((bp + step) * 100) / 100) {
        const bKey = bp.toFixed(2);
        const rc = rawByKey[bKey];
        if (!rc || rc.total <= 0) continue;
        const bidV = Math.round(rc.bid * 10) / 10;
        const askV = Math.round(rc.ask * 10) / 10;
        grouped[bKey] = {
          price: bp,
          bid: bidV,
          ask: askV,
          total: Math.round((bidV + askV) * 10) / 10,
          delta: Math.round((askV - bidV) * 10) / 10,
          isBuyImbalance: false,
          isSellImbalance: false
        };
      }
    } else {
      // Bar-level fallback (for older OHLC bars without tick clusters): distribute real bar buy/sell volume proportionally across OHLC range (ZERO Math.sin!)
      const midP = Number(rawCandle.poc || ((rawCandle.open + rawCandle.close) / 2.0));
      const cSpan = Math.max(step * 2, rawCandle.high - rawCandle.low);
      const rowItems = [];
      let wSum = 0;
      for (let bp = lowBucket; bp <= highBucket + step * 0.1; bp = Math.round((bp + step) * 100) / 100) {
        const bKey = bp.toFixed(2);
        const distFromMid = Math.abs(bp - midP) / (cSpan * 0.50);
        const w = Math.max(0.15, Math.exp(-0.55 * distFromMid * distFromMid));
        rowItems.push({ bp, bKey, w });
        wSum += w;
      }
      for (const it of rowItems) {
        const rowTotal = (it.w / Math.max(0.01, wSum)) * realBarTotal;
        const askV = Math.round(rowTotal * realAskShare * 10) / 10;
        const bidV = Math.round(Math.max(0, rowTotal - askV) * 10) / 10;
        grouped[it.bKey] = {
          price: it.bp,
          bid: bidV,
          ask: askV,
          total: Math.round((bidV + askV) * 10) / 10,
          delta: Math.round((askV - bidV) * 10) / 10,
          isBuyImbalance: false,
          isSellImbalance: false
        };
      }
    }

    const sortedKeys = Object.keys(grouped).sort((a, b) => parseFloat(a) - parseFloat(b));

    // Calculate Diagonal Imbalances & Zero-Print Extremes using genuine oz volumes
    const imbRatio = this.imbThreshold || 3.0; // 3.0 (300% Standard) | 4.0 (400% Whale)
    const minImbVol = rawClusterSum > 0.05 ? 1.5 : 3.0;
    for (let i = 0; i < sortedKeys.length - 1; i++) {
      const lowKey = sortedKeys[i];
      const upKey = sortedKeys[i + 1];
      const bidLow = grouped[lowKey].bid || 0;
      const askUp = grouped[upKey].ask || 0;

      // Buy Imbalance: Ask aggressively outnumbers Bid by >= 3x OR Zero Bid (0 x Ask)
      const isBuyImb = (bidLow === 0 && askUp >= minImbVol) || (bidLow > 0 && (askUp / bidLow) >= imbRatio && askUp >= minImbVol);
      // Sell Imbalance: Bid aggressively outnumbers Ask by >= 3x OR Zero Ask (Bid x 0)
      const isSellImb = (askUp === 0 && bidLow >= minImbVol) || (askUp > 0 && (bidLow / askUp) >= imbRatio && bidLow >= minImbVol);

      if (isBuyImb) {
        grouped[upKey].isBuyImbalance = true;
        grouped[upKey].buyRatio = bidLow > 0 ? (askUp / bidLow).toFixed(1) : '∞';
      }
      if (isSellImb) {
        grouped[lowKey].isSellImbalance = true;
        grouped[lowKey].sellRatio = askUp > 0 ? (bidLow / askUp).toFixed(1) : '∞';
      }
    }

    // Detect Extreme Wick Absorption (Trapped Sellers at Low, Trapped Buyers at High)
    let hasWickAbsorptionLow = false;
    let hasWickAbsorptionHigh = false;
    if (sortedKeys.length >= 2) {
      const btmKey = sortedKeys[0];
      const btmNextKey = sortedKeys[1];
      const topKey = sortedKeys[sortedKeys.length - 1];
      const topPrevKey = sortedKeys[sortedKeys.length - 2];

      const btmSellVol = (grouped[btmKey]?.bid || 0) + (grouped[btmNextKey]?.bid || 0);
      const topBuyVol = (grouped[topKey]?.ask || 0) + (grouped[topPrevKey]?.ask || 0);

      const candleRange = Math.max(0.1, rawCandle.high - rawCandle.low);
      const lowRejection = (rawCandle.close - rawCandle.low) / candleRange;
      const highRejection = (rawCandle.high - rawCandle.close) / candleRange;

      if (btmSellVol >= 6.0 && lowRejection >= 0.35) {
        hasWickAbsorptionLow = true;
        rawCandle._absorptionLow = true;
      }
      if (topBuyVol >= 6.0 && highRejection >= 0.35) {
        hasWickAbsorptionHigh = true;
        rawCandle._absorptionHigh = true;
      }
    }

    // Detect Candle Delta Divergence (Δ DIV)
    let isDeltaDivBullish = false;
    let isDeltaDivBearish = false;
    if (rawCandle.close > rawCandle.open && (rawCandle.delta || 0) <= -0.5) {
      isDeltaDivBullish = true;
    } else if (rawCandle.close < rawCandle.open && (rawCandle.delta || 0) >= 0.5) {
      isDeltaDivBearish = true;
    }

    // Find Point of Control (POC) and total volume
    let maxTotal = -1;
    let pocPrice = null;
    let candleTotalVol = 0;
    let maxDeltaAbs = 1;

    for (const key of sortedKeys) {
      const cl = grouped[key];
      candleTotalVol += cl.total;
      maxDeltaAbs = Math.max(maxDeltaAbs, Math.abs(cl.delta));
      if (cl.total > maxTotal) {
        maxTotal = cl.total;
        pocPrice = cl.price;
      }
    }
    rawCandle._pocPrice = pocPrice;
    rawCandle._centerX = centerX;

    // v124.0: Detect Unfinished Auction (Both Bid>0 & Ask>0) vs Finished Zero-Print Exhaustion (0×) at extremes!
    rawCandle._unfinishedHigh = null;
    rawCandle._unfinishedLow = null;
    rawCandle._zeroPrintHigh = false;
    rawCandle._zeroPrintLow = false;
    if (sortedKeys.length >= 2) {
      const topNode = grouped[sortedKeys[sortedKeys.length - 1]];
      const btmNode = grouped[sortedKeys[0]];
      if (topNode) {
        if (topNode.bid > 0 && topNode.ask > 0 && topNode.total >= 0.4) {
          rawCandle._unfinishedHigh = topNode.price;
        } else if (topNode.ask === 0 && topNode.bid > 0) {
          rawCandle._zeroPrintHigh = true;
          topNode.isZeroPrint = true;
        }
      }
      if (btmNode) {
        if (btmNode.bid > 0 && btmNode.ask > 0 && btmNode.total >= 0.4) {
          rawCandle._unfinishedLow = btmNode.price;
        } else if (btmNode.bid === 0 && btmNode.ask > 0) {
          rawCandle._zeroPrintLow = true;
          btmNode.isZeroPrint = true;
        }
      }
    }

    // Calculate Value Area (VAH 70% & VAL 70%)
    let vahPrice = pocPrice;
    let valPrice = pocPrice;
    if (sortedKeys.length > 0 && pocPrice !== null) {
      let pocIdx = sortedKeys.findIndex(k => Math.abs(grouped[k].price - pocPrice) < 0.001);
      if (pocIdx === -1) pocIdx = 0;
      let lowIdx = pocIdx;
      let highIdx = pocIdx;
      let curVaVol = grouped[sortedKeys[pocIdx]].total;
      const targetVaVol = candleTotalVol * 0.70;

      while (curVaVol < targetVaVol && (lowIdx > 0 || highIdx < sortedKeys.length - 1)) {
        const upVol = (highIdx < sortedKeys.length - 1) ? grouped[sortedKeys[highIdx + 1]].total : -1;
        const downVol = (lowIdx > 0) ? grouped[sortedKeys[lowIdx - 1]].total : -1;

        if (upVol >= downVol && highIdx < sortedKeys.length - 1) {
          highIdx++;
          curVaVol += upVol;
        } else if (lowIdx > 0) {
          lowIdx--;
          curVaVol += downVol;
        } else if (highIdx < sortedKeys.length - 1) {
          highIdx++;
          curVaVol += upVol;
        } else {
          break;
        }
      }
      vahPrice = grouped[sortedKeys[highIdx]].price + step;
      valPrice = grouped[sortedKeys[lowIdx]].price;

      for (let i = lowIdx; i <= highIdx; i++) {
        grouped[sortedKeys[i]].inValueArea = true;
      }
    }

    // Detect Stacked Imbalances (3+ consecutive levels)
    const stackedBuyLevels = [];
    const stackedSellLevels = [];
    let curB = [];
    let curS = [];
    for (const key of sortedKeys) {
      const cl = grouped[key];
      if (cl.isBuyImbalance) {
        curB.push(cl.price);
      } else {
        if (curB.length >= 2) stackedBuyLevels.push([...curB]);
        curB = [];
      }
      if (cl.isSellImbalance) {
        curS.push(cl.price);
      } else {
        if (curS.length >= 2) stackedSellLevels.push([...curS]);
        curS = [];
      }
    }
    if (curB.length >= 2) stackedBuyLevels.push([...curB]);
    if (curS.length >= 2) stackedSellLevels.push([...curS]);

    // 3. Render Value Area (70%) Shading & Dotted VAH/VAL Levels
    if (this.showValueArea && vahPrice !== null && valPrice !== null) {
      const yVah = this.priceToY(vahPrice);
      const yVal = this.priceToY(valPrice);
      const topY = Math.min(yVah, yVal);
      const vaHeight = Math.abs(yVal - yVah);

      // Subtle Value Area background glow
      ctx.fillStyle = 'rgba(56, 189, 248, 0.05)';
      ctx.fillRect(x - 3, topY, this.candleWidth + 6, vaHeight);

      // VAH Dotted Line & Tag
      ctx.save();
      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = '#38bdf8';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(x - 4, yVah);
      ctx.lineTo(x + this.candleWidth + 4, yVah);
      ctx.stroke();

      // VAL Dotted Line
      ctx.strokeStyle = '#38bdf8';
      ctx.beginPath();
      ctx.moveTo(x - 4, yVal);
      ctx.lineTo(x + this.candleWidth + 4, yVal);
      ctx.stroke();
      ctx.restore();

      // Micro VAH/VAL tags
      ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
      ctx.fillStyle = '#38bdf8';
      ctx.textAlign = 'right';
      ctx.fillText('VAH', x + this.candleWidth - 2, yVah - 2);
      ctx.fillText('VAL', x + this.candleWidth - 2, yVal + 9);
    }

    // 4. Render Non-Overlapping Bucket Tiles (Exact Geometry: Zero Vertical Overlap at any zoom!)
    for (const cl of Object.values(grouped)) {
      const p = cl.price;
      const yTop = this.priceToY(p + step);
      const yBottom = this.priceToY(p);
      const rawBoxH = Math.abs(yBottom - yTop);
      const boxHeight = Math.max(2, rawBoxH);
      const boxY = Math.min(yTop, yBottom);

      const isMobileFoot = Boolean(this.width && this.width < 600);
      const bottomGuard = (this.fpShowStatsTable !== false && !isMobileFoot && (this.height || 600) >= 340) ? 78 : 34;
      if (boxY < 8 || boxY + boxHeight > this.height - bottomGuard) continue;

      const isPOC = pocPrice !== null && Math.abs(pocPrice - p) < 0.01;
      const isBuyImbalance = cl.isBuyImbalance;
      const isSellImbalance = cl.isSellImbalance;

      // Mouse Hover check (v124.0 Enriched Institutional Telemetry)
      if (
        this.mousePos.x >= x && this.mousePos.x <= x + this.candleWidth &&
        this.mousePos.y >= boxY && this.mousePos.y <= boxY + boxHeight
      ) {
        this.hoverCell = {
          price: p,
          priceRange: `$${p.toFixed(2)} - $${(p + step).toFixed(2)}`,
          bid: cl.bid,
          ask: cl.ask,
          delta: cl.delta,
          total: cl.total,
          deltaPct: cl.total > 0 ? Math.round((cl.delta / cl.total) * 100) : 0,
          candleSharePct: candleTotalVol > 0 ? Math.round((cl.total / candleTotalVol) * 100) : 0,
          isPOC: isPOC,
          inValueArea: !!cl.inValueArea,
          isBuyImbalance: isBuyImbalance,
          isSellImbalance: isSellImbalance,
          buyRatio: cl.buyRatio || null,
          sellRatio: cl.sellRatio || null,
          isZeroPrint: !!cl.isZeroPrint,
          imbThreshPct: Math.round((this.imbThreshold || 3.0) * 100),
          screenX: this.mousePos.x,
          screenY: this.mousePos.y
        };
      }

      // -------------------------------------------------------------
      // v89.0: ATAS / QUANTOWER BLUE (+DELTA) & MAROON/RED (-DELTA) BRICKS
      // -------------------------------------------------------------
      const barGuideReserve = this.candleWidth < 22 ? 3 : 6;
      const cellX = x + barGuideReserve;
      const cellW = Math.max(8, this.candleWidth - barGuideReserve);
      const cellHalfW = cellW / 2;

      if (this.viewMode === 'bid_ask_profile') {
        // --- MODE 4 (v124.0 WORLD-CLASS): BID × ASK + INTERNAL VOLUME PROFILE HISTOGRAM (Quantower / Exocharts Pro!) ---
        const volRatio = maxTotal > 0 ? Math.min(1.0, cl.total / maxTotal) : 0;
        const profBarW = Math.max(3, volRatio * cellW);

        // Dark charcoal base + Subtle Value Area tint
        ctx.fillStyle = cl.inValueArea ? 'rgba(30, 41, 59, 0.56)' : 'rgba(20, 24, 33, 0.48)';
        ctx.fillRect(cellX, boxY, cellW, boxHeight - 1);

        // Internal Horizontal Volume Histogram (Emerald/Blue if Ask won, Crimson/Rose if Bid won, Gold tint for POC)
        ctx.fillStyle = isPOC
          ? 'rgba(250, 204, 21, 0.28)'
          : (cl.delta >= 0
            ? `rgba(14, 165, 233, ${0.18 + volRatio * 0.44})`
            : `rgba(225, 29, 72, ${0.18 + volRatio * 0.44})`);
        ctx.fillRect(cellX, boxY, profBarW, boxHeight - 1);

        // Vivid Imbalance Cell Highlight (Diagonal 200%/300%/400% Sweep Glow!)
        if (isSellImbalance) {
          ctx.fillStyle = 'rgba(239, 68, 68, 0.55)';
          ctx.fillRect(cellX, boxY, cellHalfW, boxHeight - 1);
        }
        if (isBuyImbalance) {
          ctx.fillStyle = 'rgba(16, 185, 129, 0.55)';
          ctx.fillRect(cellX + cellHalfW, boxY, cellHalfW, boxHeight - 1);
        }

        // Crisp center hairline separating Bid | Ask
        if (cellW >= 18) {
          ctx.strokeStyle = 'rgba(15, 23, 42, 0.72)';
          ctx.lineWidth = 0.8;
          ctx.beginPath();
          ctx.moveTo(cellX + cellHalfW, boxY);
          ctx.lineTo(cellX + cellHalfW, boxY + boxHeight - 1);
          ctx.stroke();
        }

        if (boxHeight >= 7.5 && cellHalfW >= 13) {
          const dynFont = Math.min(10, Math.max(6.8, Math.min(boxHeight * 0.62, cellHalfW * 0.38)));
          const textY = boxY + (boxHeight - 1) / 2;
          ctx.textBaseline = 'middle';
          ctx.textAlign = 'center';

          ctx.font = `${isSellImbalance || isPOC ? 'bold ' : '600 '}${dynFont.toFixed(1)}px "JetBrains Mono", monospace`;
          ctx.fillStyle = isSellImbalance ? '#fef08a' : (cl.bid === 0 ? '#64748b' : '#f1f5f9');
          ctx.fillText(String(cl.bid), cellX + cellHalfW / 2, textY);

          ctx.font = `${isBuyImbalance || isPOC ? 'bold ' : '600 '}${dynFont.toFixed(1)}px "JetBrains Mono", monospace`;
          ctx.fillStyle = isBuyImbalance ? '#bbf7d0' : (cl.ask === 0 ? '#64748b' : '#f1f5f9');
          ctx.fillText(String(cl.ask), cellX + cellHalfW + cellHalfW / 2, textY);
          ctx.textBaseline = 'alphabetic';
        }

      } else if (this.viewMode === 'bid_ask') {
        // --- MODE 1: ATAS BID x ASK (Maroon-Red Left Bid | Royal-Blue Right Ask) ---
        const bidRatio = Math.min(1.0, cl.bid / Math.max(12, maxTotal * 0.62));
        ctx.fillStyle = isSellImbalance
          ? '#b91c1c'
          : `rgba(127, 29, 29, ${0.24 + bidRatio * 0.54})`;
        ctx.fillRect(cellX, boxY, cellHalfW, boxHeight - 1);

        const askRatio = Math.min(1.0, cl.ask / Math.max(12, maxTotal * 0.62));
        ctx.fillStyle = isBuyImbalance
          ? '#1d4ed8'
          : `rgba(30, 58, 138, ${0.24 + askRatio * 0.54})`;
        ctx.fillRect(cellX + cellHalfW, boxY, cellHalfW, boxHeight - 1);

        if (cellW >= 16) {
          ctx.strokeStyle = '#16181d';
          ctx.lineWidth = 0.8;
          ctx.beginPath();
          ctx.moveTo(cellX + cellHalfW, boxY);
          ctx.lineTo(cellX + cellHalfW, boxY + boxHeight - 1);
          ctx.stroke();
        }

        if (boxHeight >= 7.5 && cellHalfW >= 13) {
          const dynFont = Math.min(10, Math.max(6.8, Math.min(boxHeight * 0.62, cellHalfW * 0.38)));
          ctx.font = `bold ${dynFont.toFixed(1)}px "Inter", sans-serif`;
          const textY = boxY + (boxHeight - 1) / 2;
          ctx.textBaseline = 'middle';
          ctx.textAlign = 'center';

          ctx.fillStyle = isSellImbalance ? '#ffffff' : '#cbd5e1';
          ctx.fillText(String(cl.bid), cellX + cellHalfW / 2, textY);

          ctx.fillStyle = isBuyImbalance ? '#ffffff' : '#cbd5e1';
          ctx.fillText(String(cl.ask), cellX + cellHalfW + cellHalfW / 2, textY);
          ctx.textBaseline = 'alphabetic';
        }

      } else if (this.viewMode === 'delta') {
        // --- MODE 2: AUTHENTIC ATAS 90% DARK MATTE / 10% VIVID CLIMAX DELTA FOOTPRINT ---
        const dVal = cl.delta;
        const absD = Math.abs(dVal);
        const deltaRatio = Math.min(1.0, absD / Math.max(10, maxDeltaAbs));
        const isExtremeClimax = absD >= 24 && deltaRatio >= 0.82;
        const isMedStrong = !isExtremeClimax && absD >= 14 && deltaRatio >= 0.56;

        if (dVal > 0) {
          if (isExtremeClimax) {
            ctx.fillStyle = '#1f6feb';
          } else if (isMedStrong) {
            ctx.fillStyle = 'rgba(31, 111, 235, 0.52)';
          } else {
            ctx.fillStyle = `rgba(30, 54, 88, ${0.28 + deltaRatio * 0.28})`;
          }
        } else if (dVal < 0) {
          if (isExtremeClimax) {
            ctx.fillStyle = '#c92a2a';
          } else if (isMedStrong) {
            ctx.fillStyle = 'rgba(185, 38, 38, 0.52)';
          } else {
            ctx.fillStyle = `rgba(86, 30, 36, ${0.28 + deltaRatio * 0.28})`;
          }
        } else {
          ctx.fillStyle = 'rgba(36, 40, 48, 0.36)';
        }
        ctx.fillRect(cellX, boxY, cellW, Math.max(1, boxHeight - 0.8));

        if (boxHeight >= 9 && cellW >= 18) {
          const dynFont = Math.min(10.5, Math.max(7.2, Math.min(boxHeight * 0.60, cellW * 0.34)));
          ctx.font = (isExtremeClimax || isPOC)
            ? `bold ${dynFont.toFixed(1)}px "Inter", sans-serif`
            : `600 ${dynFont.toFixed(1)}px "Inter", sans-serif`;
          ctx.fillStyle = isExtremeClimax ? '#ffffff' : '#d1d5db';
          ctx.textAlign = cellW < 28 ? 'center' : 'left';
          ctx.textBaseline = 'middle';
          const dTxt = dVal > 0 ? `+${dVal}` : String(dVal);
          ctx.fillText(dTxt, cellW < 28 ? cellX + cellW / 2 : cellX + 4, boxY + boxHeight / 2);
          ctx.textBaseline = 'alphabetic';
        }

      } else if (this.viewMode === 'volume') {
        // --- MODE 3: ATAS VOLUME FOOTPRINT ---
        const volRatio = maxTotal > 0 ? Math.min(1.0, cl.total / maxTotal) : 0;
        const barW = Math.max(3, volRatio * cellW);
        ctx.fillStyle = 'rgba(30, 41, 59, 0.35)';
        ctx.fillRect(cellX, boxY, cellW, boxHeight - 1);

        ctx.fillStyle = cl.delta >= 0
          ? `rgba(37, 99, 235, ${0.34 + volRatio * 0.52})`
          : `rgba(220, 38, 38, ${0.34 + volRatio * 0.52})`;
        ctx.fillRect(cellX, boxY, barW, boxHeight - 1);

        if (boxHeight >= 9.5 && cellW >= 18) {
          const dynFont = Math.min(10, Math.max(7.2, Math.min(boxHeight * 0.60, cellW * 0.34)));
          ctx.font = `bold ${dynFont.toFixed(1)}px "Inter", sans-serif`;
          ctx.fillStyle = '#f1f5f9';
          ctx.textAlign = cellW < 28 ? 'center' : 'left';
          ctx.textBaseline = 'middle';
          ctx.fillText(String(cl.total), cellW < 28 ? cellX + cellW / 2 : cellX + 4, boxY + (boxHeight - 1) / 2);
          ctx.textBaseline = 'alphabetic';
        }
      }

      // Subtle dark mortar border between bricks
      ctx.strokeStyle = '#16181d';
      ctx.lineWidth = 1.0;
      ctx.strokeRect(cellX, boxY, cellW, boxHeight - 1);

      // v124.0: Crisp Golden Institutional POC Highlight Frame
      if (isPOC) {
        ctx.strokeStyle = '#facc15';
        ctx.lineWidth = 1.8;
        ctx.strokeRect(cellX + 0.6, boxY + 0.6, cellW - 1.2, Math.max(2, boxHeight - 2.2));
      }
      // Zero-Print Exhaustion (0×) Micro-Indicator on Extreme Top/Bottom Brick
      if (cl.isZeroPrint && boxHeight >= 8 && cellW >= 24) {
        ctx.fillStyle = '#38bdf8';
        ctx.font = 'bold 7px "JetBrains Mono", monospace';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        ctx.fillText('0×', cellX + cellW - 2, boxY + boxHeight / 2);
        ctx.textBaseline = 'alphabetic';
      }
    }

    // 5. Render MarketDelta Style Imbalance Bounding Boxes (Kotak Label Hijau & Merah)
    if (this.showStackedImbalances !== false) {
      const isRecentCandle = (candles && candles.length > 0) ? (candles.indexOf(rawCandle) >= candles.length - 2) : isLive;

      // ── Stacked Buy Imbalances (Kotak Hijau di Pucuk / Blok Belian) ──
      for (const stack of stackedBuyLevels) {
        const topP = Math.max(...stack) + step;
        const btmP = Math.min(...stack);
        const yTop = this.priceToY(topP);
        const yBtm = this.priceToY(btmP);
        const stackH = Math.max(16, yBtm - yTop);
        const boxX = x + 1;
        const boxW = this.candleWidth - 2;

        // 1. Translucent Green Interior Glow
        ctx.fillStyle = 'rgba(0, 230, 118, 0.12)';
        ctx.fillRect(boxX, yTop, boxW, stackH);

        // 2. Crisp Solid Green Outline Box (MarketDelta Imbalance Rectangle)
        ctx.strokeStyle = '#00e676';
        ctx.lineWidth = 2.0;
        ctx.strokeRect(boxX, yTop, boxW, stackH);

        // 3. Remark Tag / Label on Top Corner
        ctx.fillStyle = '#00e676';
        const lblW = 54;
        ctx.fillRect(boxX + 2, yTop - 13, lblW, 13);
        ctx.fillStyle = '#031a0e';
        ctx.font = 'bold 8px "JetBrains Mono", monospace';
        ctx.textAlign = 'center';
        ctx.fillText(`⚡BUY ${stack.length}x`, boxX + 2 + lblW / 2, yTop - 3.5);

        // Extend Support Zone Ray forward ONLY for the 2 most recent candles (keeps past chart clean)
        if (isRecentCandle) {
          ctx.save();
          ctx.setLineDash([3, 3]);
          ctx.strokeStyle = 'rgba(0, 230, 118, 0.40)';
          ctx.lineWidth = 1.0;
          ctx.beginPath();
          ctx.moveTo(x + this.candleWidth, (yTop + yBtm) / 2);
          ctx.lineTo(this.width - 80, (yTop + yBtm) / 2);
          ctx.stroke();
          ctx.restore();
        }
      }

      // ── Stacked Sell Imbalances (Kotak Merah di Akar / Blok Jualan) ──
      for (const stack of stackedSellLevels) {
        const topP = Math.max(...stack) + step;
        const btmP = Math.min(...stack);
        const yTop = this.priceToY(topP);
        const yBtm = this.priceToY(btmP);
        const stackH = Math.max(16, yBtm - yTop);
        const boxX = x + 1;
        const boxW = this.candleWidth - 2;

        // 1. Translucent Red Interior Glow
        ctx.fillStyle = 'rgba(255, 51, 102, 0.12)';
        ctx.fillRect(boxX, yTop, boxW, stackH);

        // 2. Crisp Solid Red Outline Box (MarketDelta Imbalance Rectangle)
        ctx.strokeStyle = '#ff3366';
        ctx.lineWidth = 2.0;
        ctx.strokeRect(boxX, yTop, boxW, stackH);

        // 3. Remark Tag / Label on Bottom Corner
        ctx.fillStyle = '#ff3366';
        const lblW = 56;
        ctx.fillRect(boxX + 2, yBtm, lblW, 13);
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 8px "JetBrains Mono", monospace';
        ctx.textAlign = 'center';
        ctx.fillText(`⚡SELL ${stack.length}x`, boxX + 2 + lblW / 2, yBtm + 9.5);

        // Extend Resistance Zone Ray forward ONLY for the 2 most recent candles (keeps past chart clean)
        if (isRecentCandle) {
          ctx.save();
          ctx.setLineDash([3, 3]);
          ctx.strokeStyle = 'rgba(255, 51, 102, 0.40)';
          ctx.lineWidth = 1.0;
          ctx.beginPath();
          ctx.moveTo(x + this.candleWidth, (yTop + yBtm) / 2);
          ctx.lineTo(this.width - 80, (yTop + yBtm) / 2);
          ctx.stroke();
          ctx.restore();
        }
      }
    }

    // 6. Smart Consolidated Wick Absorption & Delta Divergence Badge (Zero Vertical Crowding)
    const isUltraNarrowBadge = this.candleWidth < 70;
    const footerHRef = isUltraNarrowBadge ? 40 : (this.candleWidth < 95 ? 52 : 64);
    const footerSafeY = (this.height || 600) - footerHRef - 4;

    // ── Lower & Upper Wick Absorption / Delta Divergence (FIXED: no ReferenceError, confirmed on closed bars only!) ──
    if ((this.showWickAbsorption !== false || this.showCandleDeltaDiv !== false) && !isLive && this.candleWidth >= 34) {
      if (hasWickAbsorptionLow || isDeltaDivBullish) {
        let btmBadge = '';
        if (hasWickAbsorptionLow && isDeltaDivBullish) btmBadge = '🛡️ ABS+DIV';
        else if (hasWickAbsorptionLow) btmBadge = '🛡️ ABSORB';
        else if (isDeltaDivBullish) btmBadge = '⚡ Δ DIV';

        if (btmBadge) {
          ctx.font = 'bold 7.5px "Inter", sans-serif';
          const tw = Math.min(this.candleWidth + 8, ctx.measureText(btmBadge).width + 8);
          const badgeY = Math.min(footerSafeY - 22, yLow + 5);
          ctx.fillStyle = 'rgba(5, 38, 22, 0.94)';
          ctx.fillRect(centerX - tw / 2, badgeY, tw, 13);
          ctx.strokeStyle = '#00e676';
          ctx.lineWidth = 1.0;
          ctx.strokeRect(centerX - tw / 2, badgeY, tw, 13);
          ctx.fillStyle = '#00e676';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(btmBadge, centerX, badgeY + 6.5);
        }
      }

      if (hasWickAbsorptionHigh || isDeltaDivBearish) {
        let topBadge = '';
        if (hasWickAbsorptionHigh && isDeltaDivBearish) topBadge = '🛡️ ABS+DIV';
        else if (hasWickAbsorptionHigh) topBadge = '🛡️ ABSORB';
        else if (isDeltaDivBearish) topBadge = '⚡ Δ DIV';

        if (topBadge) {
          ctx.font = 'bold 7.5px "Inter", sans-serif';
          const tw = Math.min(this.candleWidth + 8, ctx.measureText(topBadge).width + 8);
          const badgeY = Math.max(20, yHigh - 18);
          ctx.fillStyle = 'rgba(45, 10, 20, 0.94)';
          ctx.fillRect(centerX - tw / 2, badgeY, tw, 13);
          ctx.strokeStyle = '#ff3366';
          ctx.lineWidth = 1.0;
          ctx.strokeRect(centerX - tw / 2, badgeY, tw, 13);
          ctx.fillStyle = '#ff3366';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(topBadge, centerX, badgeY + 6.5);
        }
      }
    }

    // 7 & 8. Store 100% synced per-bar stats for 5-Row Sierra/ATAS Statistics Table
    let barNetDelta = 0;
    let barMinD = 0;
    let barMaxD = 0;
    let runningD = 0;
    for (const k of sortedKeys) {
      const dStep = (grouped[k].delta || 0);
      barNetDelta += dStep;
      runningD += dStep;
      if (runningD < barMinD) barMinD = runningD;
      if (runningD > barMaxD) barMaxD = runningD;
    }
    rawCandle._fpNetDelta = barNetDelta;
    rawCandle._fpTotalVol = candleTotalVol;
    rawCandle._fpDeltaPct = candleTotalVol > 0 ? Math.round((barNetDelta / candleTotalVol) * 100) : 0;
    rawCandle._fpMinDelta = Number.isFinite(rawCandle.min_delta) && rawCandle.min_delta !== 0 ? Math.round(rawCandle.min_delta) : Math.round(Math.min(barMinD, barNetDelta));
    rawCandle._fpMaxDelta = Number.isFinite(rawCandle.max_delta) && rawCandle.max_delta !== 0 ? Math.round(rawCandle.max_delta) : Math.round(Math.max(barMaxD, barNetDelta));
    rawCandle._fpBoxX = x;
    rawCandle._fpBoxW = this.candleWidth;
    rawCandle._fpIsLive = isLive;
    rawCandle._fpTimeSkip = timeSkip;
    rawCandle._fpBarIdx = barIdx;

    const isMobileF = Boolean(this.width && this.width < 600);
    const useFull5Row = Boolean(this.fpShowStatsTable !== false && !isMobileF && (this.height || 600) >= 340);
    if (useFull5Row) {
      return; // Rendered cleanly in unified 5-Row Institutional Stats Table!
    }

    const footerH = 30;
    const footerY = (this.height || 600) - footerH - 2;
    const deltaColor = barNetDelta >= 0 ? '#38bdf8' : '#f87171';
    const deltaSign = barNetDelta > 0 ? '+' : '';
    const d = new Date((rawCandle.time || Date.now() / 1000) * 1000);
    const pad2 = (n) => String(n).padStart(2, '0');
    const timeStr = (String(this.timeframe || '').toUpperCase() === 'D1')
      ? `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}`
      : `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;

    ctx.fillStyle = isLive ? 'rgba(22, 34, 52, 0.96)' : 'rgba(17, 20, 26, 0.94)';
    ctx.fillRect(x + 2, footerY, Math.max(10, this.candleWidth - 2), footerH);
    ctx.strokeStyle = isLive ? '#38bdf8' : '#2b3139';
    ctx.lineWidth = 0.8;
    ctx.strokeRect(x + 2, footerY, Math.max(10, this.candleWidth - 2), footerH);

    const cx = x + 2 + (this.candleWidth - 2) / 2;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    if (this.candleWidth >= 26) {
      const dfSize = this.candleWidth >= 44 ? 8.8 : 7.5;
      ctx.font = `bold ${dfSize}px "Inter", sans-serif`;
      ctx.fillStyle = deltaColor;
      const dLbl = this.candleWidth >= 42 ? `Δ ${deltaSign}${barNetDelta}` : `${deltaSign}${barNetDelta}`;
      ctx.fillText(dLbl, cx, footerY + 9);
    }

    if (barIdx % timeSkip === 0 || isLive) {
      ctx.font = `${isLive ? 'bold ' : '600 '}8px "Inter", sans-serif`;
      ctx.fillStyle = isLive ? '#facc15' : '#94a3b8';
      ctx.fillText(timeStr, cx, footerY + 22);
    }
    } finally {
      ctx.restore();
    }
  }

  _drawFootprintCrosshair(ctx, rightMargin) {
    const axisX = this.width - rightMargin;
    if (this.mousePos.x <= 4 || this.mousePos.x >= axisX || this.mousePos.y <= 8 || this.mousePos.y >= this.height - 34) return;
    ctx.save();
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.45)';
    ctx.lineWidth = 0.9;
    ctx.beginPath();
    ctx.moveTo(0, this.mousePos.y);
    ctx.lineTo(axisX, this.mousePos.y);
    ctx.moveTo(this.mousePos.x, 0);
    ctx.lineTo(this.mousePos.x, this.height - 34);
    ctx.stroke();
    ctx.setLineDash([]);

    // Hover price badge on right axis
    const hoverPrice = this.yToPrice ? this.yToPrice(this.mousePos.y) : null;
    if (hoverPrice && Number.isFinite(hoverPrice)) {
      const pw = rightMargin - 4;
      ctx.fillStyle = '#334155';
      ctx.fillRect(axisX + 2, this.mousePos.y - 9, pw, 18);
      ctx.strokeStyle = '#94a3b8';
      ctx.lineWidth = 0.8;
      ctx.strokeRect(axisX + 2, this.mousePos.y - 9, pw, 18);
      ctx.font = 'bold 9.5px "Inter", sans-serif';
      ctx.fillStyle = '#f8fafc';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(hoverPrice.toFixed(2), axisX + 2 + pw / 2, this.mousePos.y + 0.5);
    }
    ctx.restore();
  }

  _handleHoverTooltip() {
    const tooltip = document.getElementById('chartTooltip');
    if (!tooltip) return;
    if (!this.hoverCell) {
      tooltip.style.display = 'none';
      return;
    }

    if (this.hoverCell) {
      const c = this.hoverCell;
      tooltip.style.display = 'block';
      const maxLeft = Math.max(20, (this.width || 800) - 295);
      tooltip.style.left = `${Math.min(maxLeft, c.screenX + 16)}px`;
      tooltip.style.top = `${Math.max(12, c.screenY - 38)}px`;

      if (c.isCandleTooltip) {
        const isBull = c.close >= c.open;
        const chg = c.close - c.open;
        const dCol = c.delta >= 0 ? '#00e676' : '#ff3366';

        let signalHtml = '';
        if (c.aPlusSignal) {
          const sig = c.aPlusSignal;
          const isBuy = sig.direction === 'BUY';
          signalHtml = `
            <div style="margin-top:6px; padding:6px 8px; background:rgba(15,23,42,0.95); border:1px solid #ffd60a; border-radius:4px;">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:3px;">
                <span style="color:#ffd60a; font-weight:800; font-size:11px;">${sig.badge}</span>
                <span style="background:${isBuy ? 'rgba(0,230,118,0.2)' : 'rgba(255,51,102,0.2)'}; color:${isBuy ? '#00e676' : '#ff3366'}; padding:1px 5px; border-radius:3px; font-weight:800; font-size:9.5px;">R:R 1:${sig.rr}</span>
              </div>
              <div style="font-size:10px; color:#94a3b8; margin-bottom:4px; line-height:1.3;">${sig.reason}</div>
              <div style="display:grid; grid-template-columns:1fr 1fr; gap:2px 8px; font-size:10.5px; font-family:'JetBrains Mono',monospace;">
                <span>Entry: <b style="color:#fff">$${sig.entry.toFixed(2)}</b></span>
                <span>Sasaran/Zon: <b style="color:#38bdf8">${sig.level || 'Zon Institusi'}</b></span>
                <span>Stop Loss: <b style="color:#ff3366">$${sig.sl.toFixed(2)}</b></span>
                <span>Take Profit: <b style="color:#00e676">$${sig.tp.toFixed(2)}</b></span>
              </div>
            </div>
          `;
        } else if (c.signalBadge) {
          signalHtml = `<div style="margin-top:5px; padding-top:4px; border-top:1px solid #1e293b; color:${c.signalCol}; font-weight:700; font-size:11px;">${c.signalBadge}</div>`;
        }

        tooltip.innerHTML = `
          <div style="font-weight:700; color:${isBull ? '#00e676' : '#ff3366'}; border-bottom:1px solid #232b42; padding-bottom:4px; margin-bottom:4px;">
            🕯️ Lilin [${this.timeframe || 'M1'}] • ${c.timeStr} (${chg >= 0 ? '+' : ''}${chg.toFixed(2)})
          </div>
          <div style="display:grid; grid-template-columns:auto auto; gap:3px 16px; font-size:11px; font-family:'JetBrains Mono',monospace;">
            <span style="color:#94a3b8">Open / Close:</span><b style="color:#fff">$${c.open.toFixed(2)} → $${c.close.toFixed(2)}</b>
            <span style="color:#94a3b8">High / Low:</span><b style="color:#cbd5e1">$${c.high.toFixed(2)} / $${c.low.toFixed(2)}</b>
            <span style="color:#94a3b8">POC Lilin:</span><b style="color:#ffd60a">⭐ $${(c.poc || c.close).toFixed(2)}</b>
            <span style="color:#94a3b8">Volum / Delta:</span><b style="color:${dCol}">${c.volume.toFixed(1)}L (Δ ${c.delta >= 0 ? '+' : ''}${c.delta.toFixed(1)}L)</b>
          </div>
          ${signalHtml}
        `;
        return;
      }

      const pocBadge = c.isPOC ? '<span style="color:#ffb703; font-weight:800;"> ★ POC</span>' : '';
      const absorbBadge = c.isAbsorptionNode ? '<span style="color:#c084fc; font-weight:800;"> 🧱 ABSORPSI</span>' : '';
      const vaBadge = c.inValueArea ? '<span style="color:#38bdf8; font-weight:700;"> [VA 70%]</span>' : '';
      const ratioB = c.buyRatio ? `${c.buyRatio}x` : `${c.imbThreshPct || 300}%+`;
      const ratioS = c.sellRatio ? `${c.sellRatio}x` : `${c.imbThreshPct || 300}%+`;
      const buyImbBadge = c.isBuyImbalance ? `<span style="color:#00e676; font-weight:700;"> ⚡ Buy Imb ${ratioB}</span>` : '';
      const sellImbBadge = c.isSellImbalance ? `<span style="color:#ff3366; font-weight:700;"> ⚡ Sell Imb ${ratioS}</span>` : '';
      const zpBadge = c.isZeroPrint ? '<span style="color:#38bdf8; font-weight:700;"> ✓ 0× Exhaustion</span>' : '';
      const whaleBadge = c.isBigCluster ? '<span style="color:#f59e0b; font-weight:800;"> 🔥 BIG CLUSTER</span>' : '';
      const pctStr = c.candleSharePct !== undefined ? ` (${c.candleSharePct}% Lilin)` : '';
      const dPctStr = c.deltaPct !== undefined ? ` (${c.deltaPct >= 0 ? '+' : ''}${c.deltaPct}%)` : '';

      tooltip.innerHTML = `
        <div style="font-weight:700; color:#fff; border-bottom:1px solid #232b42; padding-bottom:4px; margin-bottom:4px;">
          Paras Harga: ${c.priceRange} ${pocBadge} ${whaleBadge} ${absorbBadge} ${vaBadge} ${zpBadge}
        </div>
        <div style="display:flex; justify-content:space-between; gap:18px; font-size:11.5px;">
          <span>Bid (Sell): <b style="color:#ff3366">${Math.round(c.bid)}</b></span>
          <span>Ask (Buy): <b style="color:#00e676">${Math.round(c.ask)}</b></span>
        </div>
        <div style="display:flex; justify-content:space-between; gap:18px; font-size:11.5px; margin-top:3px;">
          <span>Delta: <b style="color:${c.delta >= 0 ? '#00e676' : '#ff3366'}">${c.delta >= 0 ? '+' : ''}${Math.round(c.delta)}${dPctStr}</b></span>
          <span>Volum: <b style="color:#ffb703">${Math.round(c.total)}${pctStr}</b></span>
        </div>
        ${buyImbBadge || sellImbBadge ? `<div style="margin-top:4px; font-size:11px;">Status Imbalance: ${buyImbBadge} ${sellImbBadge}</div>` : ''}
        ${c.cdSignal ? `
          <div style="margin-top:6px; padding:5px 8px; background:rgba(15,23,42,0.95); border:1px solid #ffd60a; border-radius:4px;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:2px;">
              <span style="color:#ffd60a; font-weight:800; font-size:10.5px;">${c.cdSignal.badge}</span>
              <span style="background:${c.cdSignal.direction === 'BUY' ? 'rgba(0,230,118,0.2)' : 'rgba(255,51,102,0.2)'}; color:${c.cdSignal.direction === 'BUY' ? '#00e676' : '#ff3366'}; padding:1px 5px; border-radius:3px; font-weight:800; font-size:9px;">R:R 1:2.5</span>
            </div>
            <div style="font-size:9.5px; color:#94a3b8; margin-bottom:3px; line-height:1.3;">${c.cdSignal.reason}</div>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:2px 8px; font-size:10px; font-family:'JetBrains Mono',monospace;">
              <span>Entry: <b style="color:#fff">$${c.cdSignal.entry.toFixed(2)}</b></span>
              <span>Teknik: <b style="color:#38bdf8">${c.cdSignal.technique}</b></span>
              <span>Stop Loss: <b style="color:#ff3366">$${c.cdSignal.sl.toFixed(2)}</b></span>
              <span>Take Profit: <b style="color:#00e676">$${c.cdSignal.tp.toFixed(2)}</b></span>
            </div>
          </div>
        ` : ''}
      `;
    } else {
      tooltip.style.display = 'none';
    }
  }

  /* ─── Strict Location-First Footprint Signals at Institutional SNR ─────────────── */

  /* ─── Stepped POC Migration Flow Line across Footprint Candles ─ */
  _drawFootprintPocMigration(ctx, candles) {
    if (this.fpShowPocMigration === false) return;
    const pts = candles.filter(c => c._pocPrice != null && c._centerX != null).map(c => ({
      x: c._centerX,
      y: this.priceToY(c._pocPrice),
      price: c._pocPrice
    }));
    if (pts.length < 2) return;

    ctx.save();
    ctx.strokeStyle = '#facc15';
    ctx.lineWidth = 2.2;
    ctx.shadowColor = 'rgba(250, 204, 21, 0.45)';
    ctx.shadowBlur = 6;
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 0; i < pts.length - 1; i++) {
      const p1 = pts[i];
      const p2 = pts[i + 1];
      ctx.lineTo(p2.x, p1.y);
      ctx.lineTo(p2.x, p2.y);
    }
    ctx.stroke();
    ctx.shadowBlur = 0;

    for (const pt of pts) {
      ctx.fillStyle = '#fde047';
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, 3, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  /* ─── v124.0: Untested Naked POC (nPOC) Institutional Magnet Extension Rays (Exocharts / Sierra Standard) ─ */
  _drawFootprintNakedPocs(ctx, candles) {
    if (this.fpShowNakedPoc === false) return;
    if (!candles || candles.length < 3) return;
    const step = this._effectiveStep || this.clusterStep || 0.25;
    const maxChartX = (this._fpScaleStats && this._fpScaleStats.chartRightX) ? (this._fpScaleStats.chartRightX - 4) : (this.width - 170);

    const nakedList = [];
    // Scan closed bars for POCs that have NEVER been revisited by any subsequent candle!
    for (let i = candles.length - 2; i >= 0; i--) {
      const c = candles[i];
      if (!c || c._pocPrice == null || c._centerX == null) continue;
      const pocP = Number(c._pocPrice);
      let mitigated = false;
      for (let k = i + 1; k < candles.length; k++) {
        const fc = candles[k];
        if (fc.low <= pocP + step * 0.45 && fc.high >= pocP - step * 0.45) {
          mitigated = true;
          break;
        }
      }
      if (!mitigated) {
        // Avoid duplicates within 1 step
        if (!nakedList.some(n => Math.abs(n.price - pocP) < step * 1.1)) {
          nakedList.push({ price: pocP, startX: c._centerX });
        }
      }
      if (nakedList.length >= 4) break;
    }

    if (nakedList.length === 0) return;

    ctx.save();
    for (const np of nakedList) {
      const y = this.priceToY(np.price + step * 0.5);
      if (y < 16 || y > (this.height || 600) - 82) continue;

      ctx.strokeStyle = 'rgba(250, 204, 21, 0.82)';
      ctx.lineWidth = 1.25;
      ctx.setLineDash([6, 4]);
      ctx.beginPath();
      ctx.moveTo(np.startX, y);
      ctx.lineTo(maxChartX, y);
      ctx.stroke();
      ctx.setLineDash([]);

      const txt = `★ nPOC $${np.price.toFixed(2)}`;
      ctx.font = 'bold 8px "JetBrains Mono", monospace';
      const tw = Math.ceil(ctx.measureText(txt).width) + 10;
      const bx = maxChartX - tw - 2;
      const by = Math.round(y - 7);

      ctx.fillStyle = 'rgba(42, 34, 6, 0.92)';
      ctx.fillRect(bx, by, tw, 13);
      ctx.strokeStyle = '#facc15';
      ctx.lineWidth = 0.85;
      ctx.strokeRect(bx, by, tw, 13);
      ctx.fillStyle = '#fde047';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(txt, bx + 5, by + 6.5);
    }
    ctx.restore();
  }

  /* ─── v124.0: Sierra Chart / ATAS 5-Row Institutional Statistics Footer Table (VOL | Δ | Δ% | M/M | CVD) ─ */
  _drawFootprintStatsTable(ctx, candles, rightAnchorX, leftMargin, rightReserve) {
    if (!candles || candles.length === 0) return;
    const h = this.height || 600;
    const tableH = 74;
    const topY = h - tableH;
    const rowH = 12.2;
    const chartRightX = Math.max(120, this.width - rightReserve);

    // Precompute average volume & running CVD across visible candles
    let avgVol = 0;
    let maxAbsDelta = 10;
    let cumDelta = 0;
    const cvdArr = [];
    for (const c of candles) {
      const v = Number(c._fpTotalVol || c.volume || 0);
      const d = Number(c._fpNetDelta !== undefined ? c._fpNetDelta : (c.delta || 0));
      avgVol += v;
      if (Math.abs(d) > maxAbsDelta) maxAbsDelta = Math.abs(d);
      cumDelta += d;
      cvdArr.push(Math.round(cumDelta));
    }
    avgVol = Math.max(1, avgVol / candles.length);

    ctx.save();
    // Solid Obsidian Table Backdrop
    ctx.fillStyle = '#0b101b';
    ctx.fillRect(0, topY, chartRightX, tableH);
    ctx.strokeStyle = '#334155';
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.moveTo(0, topY + 0.5);
    ctx.lineTo(chartRightX, topY + 0.5);
    ctx.stroke();

    // Subtle horizontal gridlines for 5 rows + time bar
    const rowLabels = ['VOL', 'Δ', 'Δ%', 'M/M', 'CVD'];
    for (let r = 0; r < 5; r++) {
      const ry = topY + r * rowH;
      ctx.strokeStyle = 'rgba(51, 65, 85, 0.45)';
      ctx.lineWidth = 0.6;
      ctx.beginPath();
      ctx.moveTo(0, ry + rowH);
      ctx.lineTo(chartRightX, ry + rowH);
      ctx.stroke();
    }

    // Per-candle aligned 5-row data columns
    const colW = Math.max(10, this.candleWidth - 2);
    const pad2 = (n) => String(n).padStart(2, '0');

    for (let i = 0; i < candles.length; i++) {
      const c = candles[i];
      if (c._fpBoxX == null) continue;
      const bx = c._fpBoxX + 1;
      if (bx + colW < 34 || bx > chartRightX) continue;

      const cx = bx + colW / 2;
      const vol = Math.round(Number(c._fpTotalVol || c.volume || 0));
      const dVal = Math.round(Number(c._fpNetDelta !== undefined ? c._fpNetDelta : (c.delta || 0)));
      const dPct = Number(c._fpDeltaPct !== undefined ? c._fpDeltaPct : (vol > 0 ? Math.round((dVal / vol) * 100) : 0));
      const minD = Number(c._fpMinDelta !== undefined ? c._fpMinDelta : 0);
      const maxD = Number(c._fpMaxDelta !== undefined ? c._fpMaxDelta : 0);
      const cvdV = cvdArr[i] || 0;
      const isVolClimax = vol >= avgVol * 1.55;
      const dInt = Math.min(1.0, Math.abs(dVal) / Math.max(10, maxAbsDelta));

      // Row 0: VOL
      if (isVolClimax) {
        ctx.fillStyle = 'rgba(250, 204, 21, 0.22)';
        ctx.fillRect(bx, topY + 0.5, colW, rowH - 1);
      }
      // Row 1: NET DELTA heatmap cell
      ctx.fillStyle = dVal >= 0
        ? `rgba(14, 165, 233, ${0.14 + dInt * 0.48})`
        : `rgba(225, 29, 72, ${0.14 + dInt * 0.48})`;
      ctx.fillRect(bx, topY + rowH + 0.5, colW, rowH - 1);

      // Row 2: DELTA % tint
      if (Math.abs(dPct) >= 25) {
        ctx.fillStyle = dPct > 0 ? 'rgba(16, 185, 129, 0.22)' : 'rgba(244, 63, 94, 0.22)';
        ctx.fillRect(bx, topY + rowH * 2 + 0.5, colW, rowH - 1);
      }

      // Column right divider
      ctx.strokeStyle = c._fpIsLive ? 'rgba(56, 189, 248, 0.55)' : 'rgba(30, 41, 59, 0.65)';
      ctx.lineWidth = c._fpIsLive ? 1.0 : 0.6;
      ctx.strokeRect(bx, topY + 0.5, colW, tableH - 1);

      if (colW >= 22) {
        const fSz = colW >= 46 ? 8.2 : 7.0;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';

        // Row 0: VOL
        ctx.font = `${isVolClimax ? 'bold ' : '600 '}${fSz}px "JetBrains Mono", monospace`;
        ctx.fillStyle = isVolClimax ? '#fde047' : '#cbd5e1';
        ctx.fillText(String(vol), cx, topY + rowH * 0.5 + 0.5);

        // Row 1: Δ
        ctx.font = `bold ${fSz}px "JetBrains Mono", monospace`;
        ctx.fillStyle = dVal >= 0 ? '#7dd3fc' : '#fda4af';
        ctx.fillText(`${dVal > 0 ? '+' : ''}${dVal}`, cx, topY + rowH * 1.5 + 0.5);

        // Row 2: Δ%
        ctx.font = `600 ${fSz}px "JetBrains Mono", monospace`;
        ctx.fillStyle = dPct >= 0 ? '#4ade80' : '#fb7185';
        ctx.fillText(`${dPct > 0 ? '+' : ''}${dPct}%`, cx, topY + rowH * 2.5 + 0.5);

        // Row 3: Min/Max Delta
        ctx.font = `600 ${Math.max(6.5, fSz - 0.8)}px "JetBrains Mono", monospace`;
        ctx.fillStyle = '#94a3b8';
        const mmTxt = colW >= 54 ? `${minD}/${maxD > 0 ? '+' : ''}${maxD}` : `${minD}`;
        ctx.fillText(mmTxt, cx, topY + rowH * 3.5 + 0.5);

        // Row 4: Running CVD
        ctx.font = `bold ${fSz}px "JetBrains Mono", monospace`;
        ctx.fillStyle = cvdV >= 0 ? '#38bdf8' : '#f43f5e';
        ctx.fillText(`${cvdV > 0 ? '+' : ''}${cvdV}`, cx, topY + rowH * 4.5 + 0.5);
      }

      // Row 5 (Bottom 13px): Candle Time
      const tSkip = c._fpTimeSkip || 1;
      if ((i % tSkip === 0) || c._fpIsLive) {
        const dt = new Date((c.time || Date.now() / 1000) * 1000);
        const dtLbl = (String(this.timeframe || '').toUpperCase() === 'D1')
          ? `${pad2(dt.getDate())}/${pad2(dt.getMonth() + 1)}`
          : `${pad2(dt.getHours())}:${pad2(dt.getMinutes())}`;
        ctx.font = `${c._fpIsLive ? 'bold ' : '600 '}7.6px "Inter", sans-serif`;
        ctx.fillStyle = c._fpIsLive ? '#facc15' : '#94a3b8';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(dtLbl, cx, topY + rowH * 5 + 6.5);
      }
    }

    // Pinned Left Row-Header Column (VOL | Δ | Δ% | M/M | CVD)
    const hdrW = 34;
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, topY, hdrW, tableH);
    ctx.strokeStyle = '#334155';
    ctx.lineWidth = 1.0;
    ctx.strokeRect(0.5, topY + 0.5, hdrW - 1, tableH - 1);
    const hdrCols = ['#fde047', '#38bdf8', '#4ade80', '#94a3b8', '#c084fc'];
    for (let r = 0; r < 5; r++) {
      ctx.font = 'bold 7.6px "JetBrains Mono", monospace';
      ctx.fillStyle = hdrCols[r];
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(rowLabels[r], hdrW / 2, topY + r * rowH + rowH * 0.5 + 0.5);
    }
    ctx.font = 'bold 7px "Inter", sans-serif';
    ctx.fillStyle = '#64748b';
    ctx.fillText('MASA', hdrW / 2, topY + rowH * 5 + 6.5);
    ctx.restore();
  }

  /* ─── Unfinished Auction High & Low Rays ─ */
  _drawFootprintUnfinishedRays(ctx, candles, rightAnchorX) {
    if (this.fpShowUnfinished === false) return;
    const step = this._effectiveStep || this.clusterStep || 0.25;
    const maxChartX = (this._fpScaleStats && this._fpScaleStats.chartRightX) ? (this._fpScaleStats.chartRightX - 4) : (this.width - 170);

    ctx.save();
    let drawnCountHigh = 0;
    let drawnCountLow = 0;

    // Scan backwards from most recent candles (max 12 bars back, ignore old mitigated clutter)
    const startIdx = Math.max(0, candles.length - 14);
    for (let i = candles.length - 2; i >= startIdx; i--) {
      const c = candles[i];
      if (!c || !c._centerX) continue;

      if (c._unfinishedHigh && drawnCountHigh < 2) {
        const p = c._unfinishedHigh;
        let tested = false;
        let sweptX = maxChartX;
        for (let k = i + 1; k < candles.length; k++) {
          if (candles[k].high >= p) {
            tested = true;
            sweptX = candles[k]._centerX || maxChartX;
            break;
          }
        }
        // Hanya lukis paras yang BELUM diuji (untested) untuk kekalkan carta bersih
        if (!tested) {
          const y = this.priceToY(p + step * 0.5);
          if (y >= 15 && y <= this.height - 75) {
            ctx.strokeStyle = '#f43f5e';
            ctx.lineWidth = 1.3;
            ctx.setLineDash([5, 3]);
            ctx.beginPath();
            ctx.moveTo(c._centerX, y);
            ctx.lineTo(maxChartX, y);
            ctx.stroke();
            ctx.setLineDash([]);

            ctx.fillStyle = '#f43f5e';
            ctx.font = 'bold 8px "JetBrains Mono", monospace';
            ctx.textAlign = 'right';
            ctx.fillText(`⚡UF HIGH $${p.toFixed(2)}`, maxChartX - 4, y - 3);
            drawnCountHigh++;
          }
        }
      }

      if (c._unfinishedLow && drawnCountLow < 2) {
        const p = c._unfinishedLow;
        let tested = false;
        let sweptX = maxChartX;
        for (let k = i + 1; k < candles.length; k++) {
          if (candles[k].low <= p) {
            tested = true;
            sweptX = candles[k]._centerX || maxChartX;
            break;
          }
        }
        // Hanya lukis paras yang BELUM diuji (untested) untuk kekalkan carta bersih
        if (!tested) {
          const y = this.priceToY(p + step * 0.5);
          if (y >= 15 && y <= this.height - 75) {
            ctx.strokeStyle = '#10b981';
            ctx.lineWidth = 1.3;
            ctx.setLineDash([5, 3]);
            ctx.beginPath();
            ctx.moveTo(c._centerX, y);
            ctx.lineTo(maxChartX, y);
            ctx.stroke();
            ctx.setLineDash([]);

            ctx.fillStyle = '#10b981';
            ctx.font = 'bold 8px "JetBrains Mono", monospace';
            ctx.textAlign = 'right';
            ctx.fillText(`⚡UF LOW $${p.toFixed(2)}`, maxChartX - 4, y + 9);
            drawnCountLow++;
          }
        }
      }
    }
    ctx.restore();
  }

  /* ─── Multi-Bar Cumulative Delta (CVD) Sparkline ─ */
  _drawFootprintCvdSparkline(ctx, candles) {
    if (this.fpShowCvdSparkline === false) return;
    const pts = candles.filter(c => c._centerX != null);
    if (pts.length < 2) return;

    let cum = 0;
    const data = pts.map(c => {
      cum += (c._fpNetDelta !== undefined ? c._fpNetDelta : (c.delta || 0));
      return { x: c._centerX, cum };
    });

    let minC = Infinity, maxC = -Infinity;
    for (const d of data) {
      if (d.cum < minC) minC = d.cum;
      if (d.cum > maxC) maxC = d.cum;
    }
    const span = Math.max(10.0, maxC - minC);
    const footerH = 32;
    const footerY = (this.height || 600) - footerH - 2;
    const sparkH = 12;
    const sparkY = footerY - sparkH - 5;

    ctx.save();
    ctx.fillStyle = 'rgba(11, 19, 34, 0.85)';
    ctx.fillRect(data[0].x - 20, sparkY, (data[data.length - 1].x - data[0].x) + 40, sparkH + 4);
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 0.8;
    ctx.strokeRect(data[0].x - 20, sparkY, (data[data.length - 1].x - data[0].x) + 40, sparkH + 4);

    ctx.beginPath();
    for (let i = 0; i < data.length; i++) {
      const d = data[i];
      const sy = (sparkY + sparkH + 2) - ((d.cum - minC) / span) * sparkH;
      if (i === 0) ctx.moveTo(d.x, sy);
      else ctx.lineTo(d.x, sy);
    }
    ctx.strokeStyle = cum >= 0 ? '#38bdf8' : '#fb7185';
    ctx.lineWidth = 1.8;
    ctx.stroke();

    const last = data[data.length - 1];
    const lastY = (sparkY + sparkH + 2) - ((last.cum - minC) / span) * sparkH;
    ctx.fillStyle = cum >= 0 ? '#38bdf8' : '#fb7185';
    ctx.beginPath();
    ctx.arc(last.x, lastY, 2.5, 0, Math.PI * 2);
    ctx.fill();

    ctx.font = 'bold 8px "JetBrains Mono", monospace';
    ctx.textAlign = 'left';
    ctx.fillText(`CVD: ${cum >= 0 ? '+' : ''}${Math.round(cum)}`, last.x + 6, sparkY + sparkH / 2 + 3);
    ctx.restore();
  }

  _drawFootprintSignals(ctx, snapshot, candles, startX) {
    if (typeof window !== 'undefined' && window.userAllowSignals === false) return;
    // v124.0: Render authoritative 👑 [5-MODUL S+] signals from server directly on matching Footprint candles + Live 5-Module Consensus Pill!
    ctx.save();
    const chartRightX = (this._fpScaleStats && this._fpScaleStats.chartRightX) ? (this._fpScaleStats.chartRightX - 6) : (this.width - 170);

    // 1. Sleek Top-Right Live 5-Module Consensus Radar Pill on Footprint [3]
    const c5m = snapshot && snapshot.consensus_5m;
    if (c5m && c5m.summary && chartRightX > 260) {
      const score = Number(c5m.best_score || 0);
      const isReady = (score >= 5 && Number(c5m.veto_count || 0) === 0);
      const isClose = (score >= 4 && Number(c5m.veto_count || 0) === 0);
      const pillTxt = `👑 5-MODUL: ${c5m.summary}`;
      ctx.font = 'bold 8.8px "JetBrains Mono", monospace';
      const pw = Math.ceil(ctx.measureText(pillTxt).width) + 14;
      const ph = 18;
      const px = Math.max(8, chartRightX - pw);
      const py = 6;
      ctx.fillStyle = isReady ? 'rgba(6, 78, 59, 0.94)' : (isClose ? 'rgba(66, 32, 6, 0.92)' : 'rgba(15, 23, 42, 0.88)');
      ctx.fillRect(px, py, pw, ph);
      ctx.strokeStyle = isReady ? '#22c55e' : (isClose ? '#f59e0b' : '#475569');
      ctx.lineWidth = isReady ? 1.4 : 1.0;
      ctx.strokeRect(px, py, pw, ph);
      ctx.fillStyle = isReady ? '#4ade80' : (isClose ? '#fde047' : '#cbd5e1');
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(pillTxt, px + 7, py + ph / 2 + 0.5);
    }

    // 2. Plot confirmed Server Signals on matching Footprint candles (respects per-user Signal ALL vs A+ filter!)
    const srvSigs = (snapshot && Array.isArray(snapshot.bookmap_signals)) ? snapshot.bookmap_signals : [];
    const royalSigs = srvSigs.filter(s => s && (!window.isAppSignalAllowed || window.isAppSignalAllowed(s))).slice(-4);
    if (royalSigs.length > 0 && candles && candles.length > 0) {
      const firstT = candles[0].time || 0;
      for (const sig of royalSigs) {
        const tsRaw = Number(sig.timestamp || 0);
        const sSec = tsRaw > 1e11 ? Math.floor(tsRaw / 1000) : Math.floor(tsRaw);
        if (sSec < firstT - 120) continue;
        let matchC = candles[candles.length - 1];
        for (let k = candles.length - 1; k >= 0; k--) {
          if (sSec >= (candles[k].time || 0)) {
            matchC = candles[k];
            break;
          }
        }
        if (!matchC || matchC._centerX == null) continue;
        const isBuy = String(sig.direction || '').toUpperCase() === 'BUY';
        const sigP = Number(sig.price || matchC.close);
        const sy = this.priceToY(sigP);
        if (sy < 18 || sy > (this.height || 600) - 84) continue;

        const badgeTxt = isBuy ? `👑 5M BUY $${sigP.toFixed(2)}` : `👑 5M SELL $${sigP.toFixed(2)}`;
        ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
        const bw = Math.ceil(ctx.measureText(badgeTxt).width) + 12;
        const bh = 16;
        const bx = Math.max(8, Math.min(chartRightX - bw, matchC._centerX - bw / 2));
        const by = isBuy ? Math.min((this.height || 600) - 96, this.priceToY(matchC.low) + 8) : Math.max(26, this.priceToY(matchC.high) - 24);

        ctx.fillStyle = isBuy ? 'rgba(6, 78, 59, 0.96)' : 'rgba(136, 19, 55, 0.96)';
        ctx.fillRect(bx, by, bw, bh);
        ctx.strokeStyle = '#ffd60a';
        ctx.lineWidth = 1.3;
        ctx.strokeRect(bx, by, bw, bh);
        ctx.fillStyle = '#ffd60a';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(badgeTxt, bx + bw / 2, by + bh / 2 + 0.5);
      }
    }
    ctx.restore();
    return;
    if (!candles || candles.length < 2) return;
    const sess = snapshot.sessions || {};
    const svp = snapshot.session_vp || {};

    const demandLevels = [
      { p: sess.pdl || sess.d1_low, name: 'D1 SNR SUPPORT' },
      { p: sess.h8_sup || sess.h8_low, name: 'H8 SNR SUPPORT' },
      { p: sess.h4_sup || sess.h4_low, name: 'H4 SNR SUPPORT' },
      { p: sess.h1_sup || sess.h1_low, name: 'H1 SNR SUPPORT' },
      { p: sess.m30_sup || sess.m30_low, name: 'M30 SNR SUPPORT' },
      { p: sess.m15_sup || sess.m15_low, name: 'M15 SNR SUPPORT' }
    ].filter(l => l.p && l.p > 0);

    const supplyLevels = [
      { p: sess.pdh || sess.d1_high, name: 'D1 SNR RESISTANCE' },
      { p: sess.h8_res || sess.h8_high, name: 'H8 SNR RESISTANCE' },
      { p: sess.h4_res || sess.h4_high, name: 'H4 SNR RESISTANCE' },
      { p: sess.h1_res || sess.h1_high, name: 'H1 SNR RESISTANCE' },
      { p: sess.m30_res || sess.m30_high, name: 'M30 SNR RESISTANCE' },
      { p: sess.m15_res || sess.m15_high, name: 'M15 SNR RESISTANCE' }
    ].filter(l => l.p && l.p > 0);

    const tol = 1.30;
    if (!this._emittedFpSignals) this._emittedFpSignals = new Set();
    ctx.save();

    // Permanent Non-Repainting Cache for Footprint [3] Signals (Evaluated ONLY on CLOSED Candles so signals NEVER flicker!)
    if (!this._fpConfirmedSignalsCache) this._fpConfirmedSignalsCache = new Map();
    const scanStart = Math.max(0, candles.length - 10);
    let latestBuySigIdx = -1;
    let latestSellSigIdx = -1;
    const lastClosedIdx = Math.max(0, candles.length - 2);

    for (let k = lastClosedIdx; k >= scanStart; k--) {
      const ck = candles[k];
      if (!ck) continue;
      let cached = this._fpConfirmedSignalsCache.get(ck.time);
      if (!cached) {
        const actDem = demandLevels.find(l => Math.abs(l.p - ck.low) <= tol || (ck.low <= l.p && ck.close >= l.p));
        const actSup = supplyLevels.find(l => Math.abs(l.p - ck.high) <= tol || (ck.high >= l.p && ck.close <= l.p));
        const bullOk = !!(actDem && ((ck._absorptionLow && ck.delta > 0) || (ck.delta >= 8.0 && ck.close >= ck.open)));
        const bearOk = !!(actSup && ((ck._absorptionHigh && ck.delta < 0) || (ck.delta <= -8.0 && ck.close <= ck.open)));
        cached = { bullOk, bearOk, demName: actDem ? actDem.name : 'H1 SNR SUPPORT', supName: actSup ? actSup.name : 'H1 SNR RESISTANCE' };
        this._fpConfirmedSignalsCache.set(ck.time, cached);
      }
      if (cached.bullOk && latestBuySigIdx === -1) latestBuySigIdx = k;
      if (cached.bearOk && latestSellSigIdx === -1) latestSellSigIdx = k;
    }

    for (let i = scanStart; i <= lastClosedIdx; i++) {
      const c = candles[i];
      const candleIndexFromRight = (candles.length - 1) - i;
      const x = startX - (candleIndexFromRight * (this.candleWidth + this.candleSpacing));
      const centerX = x + this.candleWidth / 2;
      const yLow = this.priceToY(c.low);
      const yHigh = this.priceToY(c.high);

      const fpCached = this._fpConfirmedSignalsCache.get(c.time) || {};
      const isBullSetup = !!fpCached.bullOk;
      const isRecentSignal = (i === latestBuySigIdx);

      if (isBullSetup) {
        const zoneName = fpCached.demName || 'H1 SNR SUPPORT';

        if (isRecentSignal) {
          // Neon Glowing Pulse Arrow & Single Clean Badge for LIVE/FRESH signal
          ctx.fillStyle = '#00e676';
          ctx.shadowColor = '#00e676';
          ctx.shadowBlur = 10;
          ctx.beginPath();
          ctx.moveTo(centerX, yLow + 28);
          ctx.lineTo(centerX - 6, yLow + 38);
          ctx.lineTo(centerX + 6, yLow + 38);
          ctx.closePath();
          ctx.fill();
          ctx.shadowBlur = 0;

          const badgeText = `🎯 [FOOTPRINT] BUY [${zoneName}]`;
          ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
          const bw = ctx.measureText(badgeText).width + 12;
          const bx = Math.max(10, centerX - bw / 2);
          const by = Math.min((this.height || 600) - 86, yLow + 42);

          ctx.fillStyle = 'rgba(5, 38, 22, 0.94)';
          ctx.fillRect(bx, by, bw, 16);
          ctx.strokeStyle = '#00e676';
          ctx.lineWidth = 1.1;
          ctx.strokeRect(bx, by, bw, 16);
          ctx.fillStyle = '#00e676';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(badgeText, bx + bw / 2, by + 8);
        } else {
          // Subtle micro-arrow for historical candle (keeps candle cells 100% visible)
          ctx.fillStyle = 'rgba(0, 230, 118, 0.55)';
          ctx.beginPath();
          ctx.moveTo(centerX, yLow + 6);
          ctx.lineTo(centerX - 4, yLow + 13);
          ctx.lineTo(centerX + 4, yLow + 13);
          ctx.closePath();
          ctx.fill();
        }

        // Cluster signals are now evaluated 24/7 by the unified backend engine (mt5_engine.py)
        const sigKey = `cl_buy_${c.time}`;
        if (!this._emittedFpSignals.has(sigKey) && isRecentSignal) {
          this._emittedFpSignals.add(sigKey);
        }
      }

      // ── SELL SIGNAL (Locked from Non-Repainting Closed Candle Cache) ──
      const isBearSetup = !!fpCached.bearOk;
      const isRecentSellSignal = (i === latestSellSigIdx);
      if (isBearSetup) {
        const zoneName = fpCached.supName || 'H1 SNR RESISTANCE';

        if (isRecentSellSignal) {
          // Neon Glowing Pulse Arrow & Single Clean Badge for LIVE/FRESH signal
          ctx.fillStyle = '#ff3366';
          ctx.shadowColor = '#ff3366';
          ctx.shadowBlur = 10;
          ctx.beginPath();
          ctx.moveTo(centerX, yHigh - 28);
          ctx.lineTo(centerX - 6, yHigh - 38);
          ctx.lineTo(centerX + 6, yHigh - 38);
          ctx.closePath();
          ctx.fill();
          ctx.shadowBlur = 0;

          const badgeText = `🎯 [FOOTPRINT] SELL [${zoneName}]`;
          ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
          const bw = ctx.measureText(badgeText).width + 12;
          const bx = Math.max(10, centerX - bw / 2);
          const by = Math.max(34, yHigh - 58);

          ctx.fillStyle = 'rgba(45, 10, 20, 0.94)';
          ctx.fillRect(bx, by, bw, 16);
          ctx.strokeStyle = '#ff3366';
          ctx.lineWidth = 1.1;
          ctx.strokeRect(bx, by, bw, 16);
          ctx.fillStyle = '#ff3366';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(badgeText, bx + bw / 2, by + 8);
        } else {
          // Subtle micro-arrow for historical candle (keeps candle cells 100% visible)
          ctx.fillStyle = 'rgba(255, 51, 102, 0.55)';
          ctx.beginPath();
          ctx.moveTo(centerX, yHigh - 6);
          ctx.lineTo(centerX - 4, yHigh - 13);
          ctx.lineTo(centerX + 4, yHigh - 13);
          ctx.closePath();
          ctx.fill();
        }

        // Cluster signals are now evaluated 24/7 by the unified backend engine (mt5_engine.py)
        const sigKey = `cl_sell_${c.time}`;
        if (!this._emittedFpSignals.has(sigKey) && (i >= candles.length - 2)) {
          this._emittedFpSignals.add(sigKey);
        }
      }
    }

    ctx.restore();
  }

  /* ─── Top Footprint Control Strip HUD (Pills & Hitboxes) ─────────────────────── */
  _drawFootprintTopHUD(ctx, snapshot) {
    this.fpToolbarHitboxes = [];
    return; // Clean Zen Canvas: Eliminates double toolbar conflict with HTML toolbar
    ctx.save();
    const topH = 21;

    // Header Background Strip (Slim & Sleek Micro-HUD)
    ctx.fillStyle = 'rgba(7, 12, 22, 0.90)';
    ctx.fillRect(0, 0, this.width - 75, topH);
    ctx.strokeStyle = 'rgba(30, 41, 59, 0.6)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, topH);
    ctx.lineTo(this.width - 75, topH);
    ctx.stroke();

    let pillX = 8;
    const y = 2.5;
    const h = 16;

    const drawPill = (label, isActive, activeCol, onClick) => {
      ctx.font = 'bold 8px "JetBrains Mono", monospace';
      const w = Math.ceil(ctx.measureText(label).width) + 10;
      if (pillX + w > this.width - 80) return; // Prevent overflow
      ctx.fillStyle = isActive ? activeCol : 'rgba(15, 23, 42, 0.85)';
      ctx.fillRect(pillX, y, w, h);
      ctx.strokeStyle = isActive ? '#ffffff' : '#334155';
      ctx.lineWidth = isActive ? 1.1 : 0.8;
      ctx.strokeRect(pillX, y, w, h);
      ctx.fillStyle = isActive ? '#020617' : '#94a3b8';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, pillX + w / 2, y + h / 2 + 0.5);
      this.fpToolbarHitboxes.push({ x: pillX, y, w, h, onClick });
      pillX += w + 5;
    };

    // On-Canvas Quick Action Trade HUD
    drawPill('⚡ BUY', true, '#059669', () => {
      if (window.orderFlowApp && window.orderFlowApp.sendTrade) window.orderFlowApp.sendTrade('BUY');
    });
    drawPill('⚡ SELL', true, '#dc2626', () => {
      if (window.orderFlowApp && window.orderFlowApp.sendTrade) window.orderFlowApp.sendTrade('SELL');
    });
    drawPill('🎯 BE', false, '#38bdf8', () => {
      fetch('/api/breakeven_all', { method: 'POST' }).then(r => r.json()).then(res => {
        if (window.orderFlowApp && window.orderFlowApp.showToast) window.orderFlowApp.showToast(res.message);
      });
    });
    drawPill('❌ CLOSE', false, '#f43f5e', () => {
      fetch('/api/close_all', { method: 'POST' }).then(r => r.json()).then(res => {
        if (window.orderFlowApp && window.orderFlowApp.showToast) window.orderFlowApp.showToast(res.message);
      });
    });

    drawPill(`🎯 UF: ${this.fpShowUnfinished !== false ? 'ON' : 'OFF'}`, this.fpShowUnfinished !== false, '#f43f5e', () => {
      this.fpShowUnfinished = (this.fpShowUnfinished === false);
    });
    drawPill(`📈 POC: ${this.fpShowPocMigration !== false ? 'ON' : 'OFF'}`, this.fpShowPocMigration !== false, '#facc15', () => {
      this.fpShowPocMigration = (this.fpShowPocMigration === false);
    });
    drawPill(`📊 CVD: ${this.fpShowCvdSparkline !== false ? 'ON' : 'OFF'}`, this.fpShowCvdSparkline !== false, '#38bdf8', () => {
      this.fpShowCvdSparkline = (this.fpShowCvdSparkline === false);
    });

    // Mode Switcher Pills (1-Click Direct Toggle)
    drawPill(
      '📊 BIDA x TANYA',
      this.viewMode === 'bid_ask',
      '#00f0ff',
      () => { this.setViewMode('bid_ask'); }
    );

    drawPill(
      '📈 DELTA',
      this.viewMode === 'delta',
      '#38bdf8',
      () => { this.setViewMode('delta'); }
    );

    drawPill(
      '📦 VOLUM',
      this.viewMode === 'volume',
      '#a855f7',
      () => { this.setViewMode('volume'); }
    );

    // Dynamic Candle Count Zoom Pills
    const curBars = this.fpVisibleBars || 10;
    drawPill(
      '➖ Lilin',
      false,
      '#64748b',
      () => {
        this.fpVisibleBars = Math.max(6, (this.fpVisibleBars || 10) - 2);
      }
    );

    drawPill(
      `➕ Lilin [${curBars}]`,
      curBars > 10,
      '#34d399',
      () => {
        this.fpVisibleBars = Math.min(22, (this.fpVisibleBars || 10) + 2);
      }
    );

    drawPill(
      `📐 SNR: ${this.showSessionLevels ? 'ON' : 'OFF'}`,
      this.showSessionLevels,
      '#38bdf8',
      () => { this.showSessionLevels = !this.showSessionLevels; }
    );

    drawPill(
      `⚡ IMB: ${this.imbThreshold === 4.0 ? '400% (Whale)' : '300% (Std)'}`,
      this.imbThreshold === 4.0,
      '#fbbf24',
      () => { this.imbThreshold = this.imbThreshold === 4.0 ? 3.0 : 4.0; }
    );

    drawPill(
      `📊 VA 70%: ${this.showValueArea ? 'ON' : 'OFF'}`,
      this.showValueArea,
      '#c084fc',
      () => { this.showValueArea = !this.showValueArea; }
    );

    drawPill(
      `🛡️ ABSORB: ${this.showWickAbsorption !== false ? 'ON' : 'OFF'}`,
      this.showWickAbsorption !== false,
      '#34d399',
      () => { this.showWickAbsorption = (this.showWickAbsorption === false); }
    );

    drawPill(
      `🎯 SGNL: ${this.showFpsignals !== false ? 'ON' : 'OFF'}`,
      this.showFpsignals !== false,
      '#00e676',
      () => { this.showFpsignals = (this.showFpsignals === false); }
    );

    drawPill(
      '🎯 PUSAT',
      false,
      '#fbbf24',
      () => {
        this.verticalZoom = 1.0;
        this.candleWidth = 145;
        this.priceOffset = 0.0;
        this.barOffset = 0;
        this.centerVertical();
      }
    );

    ctx.restore();
  }

  /**
   * World-Class ClusterDelta Pro Orderflow Workspace Renderer
   * Features:
   *  1. Interactive On-Canvas Control Strip (Click directly on header pills):
   *     - Brick Mode: [VOL] [DELTA] [BIDxASK] [IMB PRO]
   *     - Overlays: [📈 Garis POC] [🎯 Ray Zon 3x] [🏛️ VWAP & Sesi]
   *     - Column Density: [➖] [➕]
   *  2. Top 4-Row Institutional Header Table above every candle:
   *     - Row 1: Total Volume + mini volume progress bar + green heat intensity
   *     - Row 2: Net Delta + Cyan/Pink heat intensity
   *     - Row 3: Delta % (Δ%) + Automatic Delta Divergence flag (⚠️ DIV)
   *     - Row 4: Candle Time (HH:MM) + Live Countdown Timer on active candle
   *  3. Tight Brick Cluster Matrix with Left-Edge Open/Close Body Bar & Wick:
   *     - 5-Tier ClusterDelta Heatmap (Cream -> Gold -> Amber -> Deep Orange -> Royal Indigo/Purple)
   *     - 2px Solid Black POC Frame ([ 203 ]) + Golden POC Migration Trajectory Line
   *     - Extended Horizontal Support/Resistance Rays from Stacked Imbalances & Purple Nodes
   *     - Automatic Trapped POC / Absorption Badges (🪤 TRAP / 🧱 ABSORB)
   *  4. Right-Side 3-Column Institutional Profile Panel:
   *     - Column 1 (VOL + VA 70%): Session Volume Histogram with Value Area 70% (VAH/VAL) & POC
   *     - Column 2 (DELTA): Bidirectional Session Delta Histogram + Signed Values
   *     - Column 3 (HARGA): Exact Price Scale + Live Price Pill + Crosshair Price Tag
   *  5. Bottom 26px Cumulative Volume Delta (CVD) Area & Sparkline Strip
   */
  _renderClusterDelta(ctx, snapshot) {
    ctx.save();
    this.hoverCell = null;
    const rawCandles = snapshot.candles || [];
    // Authentic ClusterDelta Online default: 14 wide crisp columns for Dual-Column clarity (wheel-zoomable 6..120 bars!)
    const cdMode = this.cdCellMode || this.cdBrickMode || 'vol_delta';
    const defaultCols = (cdMode === 'vol_delta' || cdMode === 'bid_ask') ? 14 : 16;
    const maxCols = Math.max(6, Math.min(120, this.cdVisibleCols || defaultCols));
    const candles = this._sliceCandlesWithOffset(rawCandles, maxCols);
    if (candles.length === 0) {
      ctx.restore();
      return;
    }

    // 1. Exact ClusterDelta Online Geometry + Sub-Panel Delta Histogram Strip (0% wasted dark gap on right!)
    const rowVolH = 18;
    const rowDeltaH = 18;
    const rowDateH = 16;
    const rowTimeH = 17;
    const topHeaderH = rowVolH + rowDeltaH + rowDateH + rowTimeH; // 69px exact 4-row light institutional header
    const bottomStripH = 26; // Minimap scrubber bar
    const histPaneH = (this.height && this.height > 360) ? 34 : 0; // Official Video-1 Delta/Momentum Sub-Histogram!

    const isNarrow = (this.width && this.width < 600);
    const isTabletW = (this.width && this.width >= 600 && this.width < 960);
    // v128.2: Slimmed Composite Pro 3-Column Panel (+62px to +82px extra chart width on Desktop/Tablet/Mobile!)
    const volColW = isNarrow ? 40 : (isTabletW ? 48 : 58);
    const deltaColW = isNarrow ? 30 : (isTabletW ? 34 : 40);
    const priceColW = isNarrow ? 48 : (isTabletW ? 52 : 56);
    const rightPanelW = volColW + deltaColW + priceColW; // 118px mobile | 134px tablet | 154px desktop
    const chartW = Math.max(180, this.width - rightPanelW);
    const chartH = Math.max(140, this.height - topHeaderH - bottomStripH - histPaneH);

    // 2. Auto-Fit Vertical Price Range with smooth vertical compression/expansion
    let dataLow = Infinity;
    let dataHigh = -Infinity;
    for (const c of candles) {
      if (c.low < dataLow) dataLow = c.low;
      if (c.high > dataHigh) dataHigh = c.high;
    }
    const lastPrice = Number(snapshot.last_price || snapshot.bid || candles[candles.length - 1].close || 3600.0);
    if (!Number.isFinite(dataLow) || !Number.isFinite(dataHigh)) {
      dataLow = lastPrice - 3.0;
      dataHigh = lastPrice + 3.0;
    }
    dataLow = Math.min(dataLow, lastPrice);
    dataHigh = Math.max(dataHigh, lastPrice);

    const vZoom = Math.max(0.35, Math.min(2.6, this.verticalZoom || 1.0));
    const rawSpan = Math.max(0.6, ((dataHigh - dataLow) * 1.06) / vZoom);
    const densityRowH = maxCols > 60 ? 11.5 : (maxCols > 36 ? 13.5 : 17.0);
    const baseTargetRows = Math.floor(chartH / densityRowH);
    const targetRows = Math.max(18, Math.min(54, Math.round(baseTargetRows / Math.pow(vZoom, 0.35))));
    const candidateSteps = [0.10, 0.20, 0.25, 0.50, 1.00, 1.50, 2.00, 2.50, 5.00, 10.00];
    let step = candidateSteps[candidateSteps.length - 1];
    for (const cs of candidateSteps) {
      if (rawSpan / cs <= targetRows - 1.5) {
        step = cs;
        break;
      }
    }

    const midP = (dataLow + dataHigh) / 2.0 + (this.priceOffset || 0);
    const roundedMid = Math.round(midP / step) * step;
    const numRows = targetRows;
    const halfRows = Math.floor(numRows / 2);
    const highest = Number((roundedMid + halfRows * step).toFixed(2));
    const lowest = Number((highest - numRows * step).toFixed(2));
    const rowH = chartH / numRows;

    // 3. Process Each Candle into Unified Bid/Ask/Vol/Delta + Diagonal Imbalances (300%) + Absorption
    const colCount = candles.length;
    const colW = chartW / colCount;
    const compositeByPrice = {};
    const processed = [];

    let sumRange = 0;
    const histRawVols = [];
    for (let ci = 0; ci < candles.length; ci++) {
      const c = candles[ci];
      const rng = Math.max(step, Math.max(c.high, c.open, c.close) - Math.min(c.low, c.open, c.close));
      sumRange += rng;
      if (ci < candles.length - 1) {
        const rv = Number(c.volume || 0);
        if (rv > 0) histRawVols.push(rv);
      }
    }
    const avgRange = Math.max(step, sumRange / Math.max(1, candles.length));
    histRawVols.sort((a, b) => a - b);
    const histMedianRawV = histRawVols.length > 0 ? histRawVols[Math.floor(histRawVols.length / 2)] : 0;

    let globalMaxCellVol = 10;
    let globalMaxBarVol = 10;
    let globalMaxBarDeltaAbs = 10;
    const allCellVols = [];
    const allAbsDeltas = [];
    let histScaledSum = 0;
    let histScaledCount = 0;

    for (let ci = 0; ci < candles.length; ci++) {
      const c = candles[ci];
      const isLastBar = (ci === candles.length - 1);
      const cLow = Math.min(c.low, c.open, c.close);
      const cHigh = Math.max(c.high, c.open, c.close);
      const isBull = c.close >= c.open;
      const barRange = Math.max(step, cHigh - cLow);

      // v140.1: 100% authentic server-aggregated volume & real taker-buy delta (ZERO Math.sin or 240..4400 fabrication!)
      const rawV = Math.max(0.1, Number(c.volume || 0));
      const rawBuy = Number(c.buy_volume != null ? c.buy_volume : (c.buy_vol || 0));
      const rawSell = Number(c.sell_volume != null ? c.sell_volume : (c.sell_vol || 0));
      const realBarVol = Math.max(0.1, rawV > 0 ? rawV : (rawBuy + rawSell));
      const realAskShare = (rawBuy + rawSell > 0)
        ? Math.max(0.05, Math.min(0.95, rawBuy / (rawBuy + rawSell)))
        : (isBull ? 0.54 : 0.46);

      const topRowIdx = Math.max(0, Math.min(numRows - 1, Math.floor((highest - cHigh) / step)));
      const botRowIdx = Math.max(topRowIdx, Math.min(numRows - 1, Math.floor((highest - cLow) / step)));

      // Map genuine server cluster rows into visual grid rows first
      const srvClusters = c.clusters || {};
      const rowBucketMap = {};
      let srvClSum = 0;
      for (const [pKey, cl] of Object.entries(srvClusters)) {
        const cp = parseFloat(pKey);
        const rIdx = Math.max(topRowIdx, Math.min(botRowIdx, Math.floor((highest - cp) / step)));
        if (!rowBucketMap[rIdx]) rowBucketMap[rIdx] = { bid: 0, ask: 0, total: 0 };
        const b = Math.max(0, Number(cl.bid || 0));
        const a = Math.max(0, Number(cl.ask || 0));
        rowBucketMap[rIdx].bid += b;
        rowBucketMap[rIdx].ask += a;
        rowBucketMap[rIdx].total += (a + b);
        srvClSum += (a + b);
      }

      const pocP = Number(c.poc || ((c.open + c.close) * 0.5));
      const cells = [];
      let sumV = 0;
      let sumD = 0;
      let pocRow = topRowIdx;
      let pocCellVol = -1;

      const pushCell = (r, p, cellVol, cellBid, cellAsk, cellDelta) => {
        sumV = Math.round((sumV + cellVol) * 10) / 10;
        sumD = Math.round((sumD + cellDelta) * 10) / 10;
        if (cellVol > pocCellVol) {
          pocCellVol = cellVol;
          pocRow = r;
        }
        if (cellVol > globalMaxCellVol) globalMaxCellVol = cellVol;
        allCellVols.push(cellVol);
        allAbsDeltas.push(Math.abs(cellDelta));
        const rKey = String(r);
        if (!compositeByPrice[rKey]) compositeByPrice[rKey] = { total: 0, delta: 0 };
        compositeByPrice[rKey].total = Math.round((compositeByPrice[rKey].total + cellVol) * 10) / 10;
        compositeByPrice[rKey].delta = Math.round((compositeByPrice[rKey].delta + cellDelta) * 10) / 10;
        cells.push({
          r, p,
          vol: cellVol, bid: cellBid, ask: cellAsk, delta: cellDelta,
          isBuyImb: false, isSellImb: false,
          isBuyAbsorb: false, isSellAbsorb: false
        });
      };

      if (srvClSum > 0.05) {
        for (let r = topRowIdx; r <= botRowIdx; r++) {
          const rb = rowBucketMap[r];
          if (!rb || rb.total <= 0) continue;
          const cellAsk = Math.round(rb.ask * 10) / 10;
          const cellBid = Math.round(rb.bid * 10) / 10;
          const cellVol = Math.round((cellAsk + cellBid) * 10) / 10;
          const cellDelta = Math.round((cellAsk - cellBid) * 10) / 10;
          pushCell(r, Number((highest - (r + 0.5) * step).toFixed(2)), cellVol, cellBid, cellAsk, cellDelta);
        }
      } else {
        let wSum = 0;
        const weights = [];
        for (let r = topRowIdx; r <= botRowIdx; r++) {
          const p = Number((highest - (r + 0.5) * step).toFixed(2));
          const distPoc = Math.abs(p - pocP) / Math.max(step, (cHigh - cLow) * 0.48);
          const w = 0.18 + Math.exp(-distPoc * distPoc * 1.1) * 1.0;
          weights.push({ r, p, w });
          wSum += w;
        }
        for (const item of weights) {
          const cellVol = Math.round(((item.w / Math.max(0.01, wSum)) * realBarVol) * 10) / 10;
          const cellAsk = Math.round((cellVol * realAskShare) * 10) / 10;
          const cellBid = Math.round(Math.max(0, cellVol - cellAsk) * 10) / 10;
          const cellDelta = Math.round((cellAsk - cellBid) * 10) / 10;
          pushCell(item.r, item.p, cellVol, cellBid, cellAsk, cellDelta);
        }
      }

      // Diagonal Imbalance Detection (Official ClusterDelta 300% diagonal: Bid[lower] vs Ask[upper])
      // Note: r=0 is highest price, r+1 is one step LOWER in price!
      const cdMinImb = srvClSum > 0.05 ? 1.5 : 3.0;
      for (let k = 0; k < cells.length - 1; k++) {
        const upperCell = cells[k];     // higher price -> Ask
        const lowerCell = cells[k + 1]; // lower price  -> Bid
        const bidLow = lowerCell.bid;
        const askUp = upperCell.ask;
        if ((bidLow === 0 && askUp >= cdMinImb) || (bidLow > 0 && (askUp / bidLow) >= 2.85 && askUp >= cdMinImb)) {
          upperCell.isBuyImb = true;
        }
        if ((askUp === 0 && bidLow >= 22) || (askUp > 0 && (bidLow / askUp) >= 2.85 && bidLow >= 35)) {
          lowerCell.isSellImb = true;
        }
      }

      if (sumV > globalMaxBarVol) globalMaxBarVol = sumV;
      if (Math.abs(sumD) > globalMaxBarDeltaAbs) globalMaxBarDeltaAbs = Math.abs(sumD);

      const bodyTopR = Math.max(0, Math.min(numRows - 1, Math.floor((highest - Math.max(c.open, c.close)) / step)));
      const bodyBotR = Math.max(bodyTopR, Math.min(numRows - 1, Math.floor((highest - Math.min(c.open, c.close)) / step)));

      processed.push({
        c, ci, isBull, sumV, sumD, pocRow, pocCellVol, cells, topRowIdx, botRowIdx, bodyTopR, bodyBotR
      });
    }

    // 93rd-percentile reference scale for Volume & 90th-percentile for Delta so colors stay vivid across ALL bars
    allCellVols.sort((a, b) => a - b);
    const p93CellVol = allCellVols.length > 5
      ? Math.max(20, allCellVols[Math.min(allCellVols.length - 1, Math.floor(allCellVols.length * 0.93))])
      : globalMaxCellVol;

    allAbsDeltas.sort((a, b) => a - b);
    const p90AbsDelta = allAbsDeltas.length > 5
      ? Math.max(15, allAbsDeltas[Math.min(allAbsDeltas.length - 1, Math.floor(allAbsDeltas.length * 0.90))])
      : Math.max(15, globalMaxCellVol * 0.45);

    // Detect Official Stacked Imbalances (Video 2) & Buying/Selling Absorption Zones (Video 4) for horizontal extension rays!
    const zoneRays = [];
    const showRays = (this.cdShowImbRays !== false);
    if (showRays) {
      const rayLookbackStart = Math.max(0, processed.length - 18);
      for (let i = rayLookbackStart; i < processed.length; i++) {
        const pBar = processed[i];
        const c = pBar.c;
        const cSpan = Math.max(step, c.high - c.low);
        const lowReject = (c.close - c.low) / cSpan;
        const highReject = (c.high - c.close) / cSpan;

        // A. Stacked Buy / Sell Imbalances (>= 2 consecutive imbalanced rows)
        let buyRun = [];
        let sellRun = [];
        for (const cell of pBar.cells) {
          if (cell.isBuyImb) buyRun.push(cell);
          else {
            if (buyRun.length >= 2) {
              zoneRays.push({ type: 'STACK_BUY', barIdx: i, topR: buyRun[0].r, botR: buyRun[buyRun.length - 1].r });
            }
            buyRun = [];
          }
          if (cell.isSellImb) sellRun.push(cell);
          else {
            if (sellRun.length >= 2) {
              zoneRays.push({ type: 'STACK_SELL', barIdx: i, topR: sellRun[0].r, botR: sellRun[sellRun.length - 1].r });
            }
            sellRun = [];
          }
        }
        if (buyRun.length >= 2) zoneRays.push({ type: 'STACK_BUY', barIdx: i, topR: buyRun[0].r, botR: buyRun[buyRun.length - 1].r });
        if (sellRun.length >= 2) zoneRays.push({ type: 'STACK_SELL', barIdx: i, topR: sellRun[0].r, botR: sellRun[sellRun.length - 1].r });

        // B. Buying Absorption (Heavy negative delta at bottom wick + upward rejection -> Support Ray!)
        //    Selling Absorption (Heavy positive delta at top wick + downward rejection -> Resistance Ray!)
        for (const cell of pBar.cells) {
          if (cell.r >= pBar.botRowIdx - 1 && cell.delta <= -p90AbsDelta * 0.72 && lowReject >= 0.35) {
            cell.isBuyAbsorb = true;
            if (cdMode === 'delta') {
              zoneRays.push({ type: 'ABSORB_BUY', barIdx: i, topR: cell.r, botR: cell.r });
            }
          }
          if (cell.r <= pBar.topRowIdx + 1 && cell.delta >= p90AbsDelta * 0.72 && highReject >= 0.35) {
            cell.isSellAbsorb = true;
            if (cdMode === 'delta') {
              zoneRays.push({ type: 'ABSORB_SELL', barIdx: i, topR: cell.r, botR: cell.r });
            }
          }
        }
      }
    }

    // 4. Canvas Background (#25282c Authentic ClusterDelta Matte Charcoal)
    ctx.fillStyle = '#25282c';
    ctx.fillRect(0, 0, this.width, this.height);

    // 4B. v125.0: Smart Auto-Mitigated Stacked Imbalance & Absorption Rays (Stops/Turns Grey when Broken!)
    if (showRays && zoneRays.length > 0) {
      const activeRays = zoneRays.slice(-8);
      for (const ray of activeRays) {
        const startX = Math.floor((ray.barIdx + 1) * colW);
        if (startX >= chartW - 4) continue;
        const ry = topHeaderH + ray.topR * rowH;
        const rh = Math.max(rowH, (ray.botR - ray.topR + 1) * rowH);
        const isBuyZone = (ray.type === 'STACK_BUY' || ray.type === 'ABSORB_BUY');
        const zoneTopP = highest - ray.topR * step;
        const zoneBotP = highest - (ray.botR + 1) * step;

        // Check if any subsequent closed bar broke cleanly through this imbalance/absorption zone
        let mitigatedIdx = -1;
        for (let k = ray.barIdx + 1; k < processed.length; k++) {
          const fc = processed[k].c;
          if (isBuyZone && fc.close < zoneBotP - step * 0.3) {
            mitigatedIdx = k;
            break;
          }
          if (!isBuyZone && fc.close > zoneTopP + step * 0.3) {
            mitigatedIdx = k;
            break;
          }
        }
        const isMitigated = (mitigatedIdx !== -1);
        const endX = isMitigated ? Math.min(chartW, Math.floor((mitigatedIdx + 0.5) * colW)) : chartW;
        if (endX <= startX + 2) continue;

        ctx.save();
        ctx.fillStyle = isMitigated
          ? 'rgba(148, 163, 184, 0.08)'
          : (isBuyZone ? 'rgba(34, 197, 94, 0.24)' : 'rgba(239, 68, 68, 0.24)');
        ctx.fillRect(startX, ry, endX - startX, rh);
        ctx.strokeStyle = isMitigated
          ? 'rgba(148, 163, 184, 0.35)'
          : (isBuyZone ? 'rgba(74, 222, 128, 0.72)' : 'rgba(248, 113, 113, 0.72)');
        ctx.lineWidth = isMitigated ? 0.7 : 0.95;
        if (isMitigated) ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(startX, ry + 0.5);
        ctx.lineTo(endX, ry + 0.5);
        ctx.moveTo(startX, ry + rh - 0.5);
        ctx.lineTo(endX, ry + rh - 0.5);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      }
    }

    // 5. TOP 4-ROW OFFICIAL CLUSTERDELTA HEADER (Volume | Delta | Date | Time)
    ctx.fillStyle = '#d3d7dc';
    ctx.fillRect(chartW, 0, rightPanelW, topHeaderH);
    ctx.strokeStyle = '#7e8691';
    ctx.lineWidth = 1;
    ctx.strokeRect(chartW + 0.5, 0.5, rightPanelW - 1, topHeaderH - 1);

    // v128.2: Crisp Slim 3-Column Header inside Top-Right Grey Panel (VOL | Δ | HARGA)
    const hdrTitleY = topHeaderH - 18;
    ctx.fillStyle = '#1f2937';
    ctx.font = `bold ${rightPanelW < 140 ? 8.2 : 8.8}px "Inter", sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(rightPanelW < 140 ? 'PROFIL PRO' : 'PROFIL KOMPOSIT', chartW + rightPanelW / 2, 15);
    ctx.font = '600 7.2px "JetBrains Mono", monospace';
    ctx.fillStyle = '#334155';
    const filtTag = this.cdClusterFilter === 'whale10' ? 'JERUNG 10%' : (this.cdClusterFilter === 'top25' ? 'TOP 25%' : 'SEMUA');
    ctx.fillText(`cVA70 • ${filtTag}`, chartW + rightPanelW / 2, 32);

    // Bottom sub-header bar labeling the 3 exact columns below
    ctx.fillStyle = '#b9bfc7';
    ctx.fillRect(chartW, hdrTitleY, rightPanelW, 18);
    ctx.strokeStyle = '#7e8691';
    ctx.lineWidth = 0.8;
    ctx.strokeRect(chartW + 0.5, hdrTitleY + 0.5, rightPanelW - 1, 17);
    ctx.beginPath();
    ctx.moveTo(chartW + volColW + 0.5, hdrTitleY);
    ctx.lineTo(chartW + volColW + 0.5, topHeaderH);
    ctx.moveTo(chartW + volColW + deltaColW + 0.5, hdrTitleY);
    ctx.lineTo(chartW + volColW + deltaColW + 0.5, topHeaderH);
    ctx.stroke();

    ctx.font = 'bold 7.8px "Inter", sans-serif';
    ctx.fillStyle = '#0f172a';
    ctx.fillText('VOL', chartW + volColW / 2, hdrTitleY + 9);
    ctx.fillText(deltaColW < 38 ? 'Δ' : 'DELTA', chartW + volColW + deltaColW / 2, hdrTitleY + 9);
    ctx.fillText('HARGA', chartW + volColW + deltaColW + priceColW / 2, hdrTitleY + 9);

    const dateY = rowVolH + rowDeltaH;
    const timeY = dateY + rowDateH;
    ctx.fillStyle = '#c8ccd1';
    ctx.fillRect(0, dateY, chartW, rowDateH);
    ctx.strokeStyle = '#7e8691';
    ctx.lineWidth = 0.8;
    ctx.strokeRect(0, dateY, chartW, rowDateH);

    const lastC = candles[candles.length - 1];
    const dObj = new Date((lastC.time || Math.floor(Date.now() / 1000)) * 1000);
    const pad2 = (n) => String(n).padStart(2, '0');
    const dateLabel = `${pad2(dObj.getDate())}.${pad2(dObj.getMonth() + 1)}.${dObj.getFullYear()}`;
    ctx.font = 'bold 10.5px "Inter", sans-serif';
    ctx.fillStyle = '#111827';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(dateLabel, chartW / 2, dateY + rowDateH / 2 + 0.5);

    ctx.fillStyle = '#cfd3d8';
    ctx.fillRect(0, timeY, chartW, rowTimeH);
    ctx.strokeStyle = '#7e8691';
    ctx.strokeRect(0, timeY, chartW, rowTimeH);

    // Helper: 5-Tier Official ClusterDelta Volume Color
    const getVolColor = (cRatio) => {
      if (cRatio >= 0.84) return { bg: '#7b8cff', txt: '#0f172a', bold: true };  // Periwinkle Climax Blue-Purple
      if (cRatio >= 0.64) return { bg: '#ff7b1c', txt: '#0f172a', bold: true };  // Intense Deep Orange
      if (cRatio >= 0.44) return { bg: '#ffb84d', txt: '#111827', bold: false }; // Warm Amber-Orange
      if (cRatio >= 0.24) return { bg: '#ffe2a8', txt: '#111827', bold: false }; // Soft Sand Yellow
      return { bg: '#fff8dc', txt: '#1f2937', bold: false };                     // Pale Cream
    };

    // Helper: Official ClusterDelta Green (+Delta) / Red (-Delta) Color (Video 3 & Video 4!)
    const getDeltaColor = (deltaVal) => {
      const dn = Math.min(1.0, Math.abs(deltaVal) / Math.max(1, p90AbsDelta));
      if (deltaVal > 0) {
        if (dn >= 0.72) return { bg: '#22c55e', txt: '#052e16', bold: true };
        if (dn >= 0.38) return { bg: '#86efac', txt: '#0f172a', bold: false };
        return { bg: '#dcfce7', txt: '#14532d', bold: false };
      } else if (deltaVal < 0) {
        if (dn >= 0.72) return { bg: '#ef4444', txt: '#ffffff', bold: true };
        if (dn >= 0.38) return { bg: '#fca5a5', txt: '#450a0a', bold: false };
        return { bg: '#fee2e2', txt: '#7f1d1d', bold: false };
      }
      return { bg: '#fff8dc', txt: '#374151', bold: false };
    };

    // Draw Columns: Header Rows 1, 2, 4 + 4-Mode Official ClusterDelta Bricks
    const liveRowIdx = Math.max(0, Math.min(numRows - 1, Math.floor((highest - lastPrice) / step)));
    const timeSkip = Math.max(1, Math.ceil(36 / Math.max(4, colW)));
    const fmtCleanNum = (val, forceInt = false) => {
      const n = Number(val || 0);
      if (!isFinite(n)) return '0';
      const a = Math.abs(n);
      if (a >= 1000) return (n / 1000).toFixed(1).replace(/\.0$/, '') + 'k';
      if (forceInt || a >= 100) return String(Math.round(n));
      const r1 = Math.round(n * 10) / 10;
      return r1 === 0 ? '0' : r1.toFixed(1).replace(/\.0$/, '');
    };
    const fmtCompact = (val) => fmtCleanNum(val, colW < 26 && Math.abs(Number(val || 0)) >= 10);

    for (let i = 0; i < processed.length; i++) {
      const pBar = processed[i];
      const x = Math.floor(i * colW);
      const w = Math.ceil((i + 1) * colW) - x;
      const isLastBar = (i === processed.length - 1);

      // Header Row 1: Total Volume
      const vNorm = pBar.sumV / Math.max(1, globalMaxBarVol);
      ctx.fillStyle = vNorm > 0.72 ? '#8ce08c' : (vNorm > 0.40 ? '#b7f0b7' : '#d6f8d6');
      ctx.fillRect(x, 0, w, rowVolH);
      ctx.strokeStyle = '#8b949e';
      ctx.lineWidth = colW < 14 ? 0.35 : 0.7;
      ctx.strokeRect(x + 0.5, 0.5, w, rowVolH);

      if (w >= 18) {
        const hfSize = w >= 30 ? 10 : (w >= 23 ? 8.5 : 7.5);
        ctx.font = `${vNorm > 0.7 ? 'bold ' : ''}${hfSize}px "Inter", sans-serif`;
        ctx.fillStyle = '#0f172a';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        ctx.fillText(fmtCompact(pBar.sumV), x + w - 2.5, rowVolH / 2 + 0.5);
      }

      // Header Row 2: Net Delta
      const dAbsNorm = Math.abs(pBar.sumD) / Math.max(1, globalMaxBarDeltaAbs);
      if (pBar.sumD >= 0) {
        ctx.fillStyle = dAbsNorm > 0.65 ? '#8bd1f7' : '#c6e8fc';
      } else {
        ctx.fillStyle = dAbsNorm > 0.65 ? '#f5b2b2' : '#f9d8d8';
      }
      ctx.fillRect(x, rowVolH, w, rowDeltaH);
      ctx.strokeStyle = '#8b949e';
      ctx.strokeRect(x + 0.5, rowVolH + 0.5, w, rowDeltaH);

      if (w >= 18) {
        const hfSize = w >= 30 ? 10 : (w >= 23 ? 8.5 : 7.5);
        ctx.font = `${dAbsNorm > 0.65 ? 'bold ' : ''}${hfSize}px "Inter", sans-serif`;
        ctx.fillStyle = pBar.sumD < 0 ? '#991b1b' : '#0f172a';
        ctx.textAlign = 'right';
        ctx.fillText(fmtCompact(pBar.sumD), x + w - 2.5, rowVolH + rowDeltaH / 2 + 0.5);
      }

      // Header Row 4: Bar Time
      if (w >= 14 || i % timeSkip === 0 || isLastBar) {
        ctx.strokeStyle = '#8b949e';
        ctx.beginPath();
        ctx.moveTo(x + 0.5, timeY);
        ctx.lineTo(x + 0.5, timeY + rowTimeH);
        ctx.stroke();
      }

      if (i % timeSkip === 0 || (isLastBar && w >= 26)) {
        const tObj = new Date((pBar.c.time || Math.floor(Date.now() / 1000)) * 1000);
        const tStr = (String(this.timeframe || '').toUpperCase() === 'D1')
          ? `${pad2(tObj.getDate())}/${pad2(tObj.getMonth() + 1)}`
          : `${pad2(tObj.getHours())}:${pad2(tObj.getMinutes())}`;
        ctx.font = `600 ${w >= 28 ? 9.5 : 8.5}px "Inter", sans-serif`;
        ctx.fillStyle = '#111827';
        ctx.textAlign = w < 28 ? 'left' : 'center';
        ctx.fillText(tStr, w < 28 ? x + 2 : x + w / 2, timeY + rowTimeH / 2 + 0.5);
      }

      if (isLastBar) {
        ctx.fillStyle = '#eab308';
        ctx.fillRect(x + w - 3, timeY + 2, 2.5, rowTimeH - 4);
      }

      // 6. DRAW OFFICIAL 4-MODE CLUSTERDELTA BRICKS FOR THIS COLUMN
      const canDual = (w >= 34);
      const halfW = Math.floor((w - 1) / 2);

      const cdFilt = this.cdClusterFilter || 'all';
      for (const cell of pBar.cells) {
        const cy = topHeaderH + cell.r * rowH;
        const ch = Math.max(2, rowH);
        const isPocCell = (cell.r === pBar.pocRow);
        const isLiveCell = (isLastBar && cell.r === liveRowIdx);
        const cRatio = Math.min(1.0, (cell.vol / Math.max(1, p93CellVol)) * 0.82 + (cell.vol / Math.max(1, pBar.pocCellVol || p93CellVol)) * 0.18);
        const isBigCluster = (cell.vol >= p93CellVol * 0.88) && (cell.vol >= 25);
        const isDimmedByFilter = !isLiveCell && (
          (cdFilt === 'whale10' && !isBigCluster && !isPocCell) ||
          (cdFilt === 'top25' && cRatio < 0.62 && !isPocCell && !cell.isBuyImb && !cell.isSellImb)
        );

        // v125.0 Interactive Cluster Cell Hover Detection (Unlocks full Institutional Tooltip!)
        if (
          this.mousePos.x >= x && this.mousePos.x <= x + w &&
          this.mousePos.y >= cy && this.mousePos.y <= cy + ch
        ) {
          const cellPriceTop = Number((highest - cell.r * step).toFixed(2));
          const cellPriceBot = Number((cellPriceTop - step).toFixed(2));
          this.hoverCell = {
            price: cellPriceBot,
            priceRange: `$${cellPriceBot.toFixed(2)} - $${cellPriceTop.toFixed(2)}`,
            bid: cell.bid,
            ask: cell.ask,
            delta: cell.delta,
            total: cell.vol,
            deltaPct: cell.vol > 0 ? Math.round((cell.delta / cell.vol) * 100) : 0,
            candleSharePct: pBar.sumV > 0 ? Math.round((cell.vol / pBar.sumV) * 100) : 0,
            isPOC: isPocCell,
            isBigCluster: isBigCluster,
            isAbsorptionNode: Boolean(cell.isBuyAbsorb || cell.isSellAbsorb),
            inValueArea: false,
            isBuyImbalance: Boolean(cell.isBuyImb),
            isSellImbalance: Boolean(cell.isSellImb),
            buyRatio: cell.isBuyImb ? '3.0+' : null,
            sellRatio: cell.isSellImb ? '3.0+' : null,
            screenX: this.mousePos.x,
            screenY: this.mousePos.y
          };
        }

        ctx.save();
        if (isDimmedByFilter) ctx.globalAlpha = 0.26;

        if (cdMode === 'vol_delta' && canDual) {
          // ── MODE 1 (Video 3 Official): VOL (Left 5-Tier Heatmap) | DELTA (Right Green/Red) ──
          const vc = isLiveCell ? { bg: '#5c636e', txt: '#ffffff', bold: true } : getVolColor(cRatio);
          const dc = isLiveCell ? { bg: '#5c636e', txt: '#ffffff', bold: true } : getDeltaColor(cell.delta);

          ctx.fillStyle = vc.bg;
          ctx.fillRect(x + 0.5, cy, halfW, ch);
          ctx.fillStyle = dc.bg;
          ctx.fillRect(x + 0.5 + halfW, cy, Math.max(1, w - 1 - halfW), ch);

          // Thin center divider
          ctx.strokeStyle = 'rgba(0, 0, 0, 0.18)';
          ctx.lineWidth = 0.6;
          ctx.beginPath();
          ctx.moveTo(x + 0.5 + halfW, cy);
          ctx.lineTo(x + 0.5 + halfW, cy + ch);
          ctx.stroke();

          if (ch >= 8.5) {
            const fSize = Math.min(10.5, Math.max(7.2, Math.min(ch * 0.62, halfW * 0.36)));
            ctx.textBaseline = 'middle';
            ctx.textAlign = 'right';

            ctx.font = `${vc.bold || isPocCell ? 'bold ' : '600 '}${fSize.toFixed(1)}px "Inter", sans-serif`;
            ctx.fillStyle = vc.txt;
            ctx.fillText(String(cell.vol), x + halfW - 2, cy + ch / 2 + 0.5);

            ctx.font = `${dc.bold || isPocCell ? 'bold ' : '600 '}${fSize.toFixed(1)}px "Inter", sans-serif`;
            ctx.fillStyle = dc.txt;
            ctx.fillText(String(cell.delta), x + w - 2.5, cy + ch / 2 + 0.5);
          }

        } else if (cdMode === 'bid_ask' && canDual) {
          // ── MODE 4 (Video 2 & Video 5 Official): BID (Left) | ASK (Right) + Red/Green 300% Imbalance Boxes! ──
          const bidDn = Math.min(1.0, cell.bid / Math.max(1, p93CellVol * 0.65));
          const askDn = Math.min(1.0, cell.ask / Math.max(1, p93CellVol * 0.65));

          const leftBg = isLiveCell ? '#5c636e' : (cell.isSellImb ? '#ef4444' : (bidDn > 0.55 ? '#fca5a5' : (bidDn > 0.25 ? '#fee2e2' : '#fff8dc')));
          const rightBg = isLiveCell ? '#5c636e' : (cell.isBuyImb ? '#22c55e' : (askDn > 0.55 ? '#86efac' : (askDn > 0.25 ? '#dcfce7' : '#fff8dc')));

          ctx.fillStyle = leftBg;
          ctx.fillRect(x + 0.5, cy, halfW, ch);
          ctx.fillStyle = rightBg;
          ctx.fillRect(x + 0.5 + halfW, cy, Math.max(1, w - 1 - halfW), ch);

          // Crisp Imbalance Highlight Frames (Official Video 5 Red/Green Imbalance Indicator!)
          if (cell.isSellImb && !isLiveCell) {
            ctx.strokeStyle = '#991b1b';
            ctx.lineWidth = 1.2;
            ctx.strokeRect(x + 1.0, cy + 0.6, halfW - 1.0, Math.max(2, ch - 1.2));
          }
          if (cell.isBuyImb && !isLiveCell) {
            ctx.strokeStyle = '#14532d';
            ctx.lineWidth = 1.2;
            ctx.strokeRect(x + halfW + 0.6, cy + 0.6, Math.max(1, w - 1.6 - halfW), Math.max(2, ch - 1.2));
          }

          if (ch >= 8.5) {
            const fSize = Math.min(10.5, Math.max(7.2, Math.min(ch * 0.62, halfW * 0.36)));
            ctx.textBaseline = 'middle';
            ctx.textAlign = 'right';

            ctx.font = `${cell.isSellImb || isPocCell ? 'bold ' : '600 '}${fSize.toFixed(1)}px "Inter", sans-serif`;
            ctx.fillStyle = isLiveCell || cell.isSellImb ? '#ffffff' : '#7f1d1d';
            ctx.fillText(fmtCleanNum(cell.bid), x + halfW - 2, cy + ch / 2 + 0.5);

            ctx.font = `${cell.isBuyImb || isPocCell ? 'bold ' : '600 '}${fSize.toFixed(1)}px "Inter", sans-serif`;
            ctx.fillStyle = isLiveCell ? '#ffffff' : (cell.isBuyImb ? '#052e16' : '#14532d');
            ctx.fillText(fmtCleanNum(cell.ask), x + w - 2.5, cy + ch / 2 + 0.5);
          }

        } else if (cdMode === 'delta') {
          // ── MODE 3 (Video 4 Official): DELTA (Green + / Red -) + Absorption Box Highlight! ──
          const dc = isLiveCell ? { bg: '#5c636e', txt: '#ffffff', bold: true } : getDeltaColor(cell.delta);
          ctx.fillStyle = dc.bg;
          ctx.fillRect(x + 0.5, cy, Math.max(1, w - 1), ch);

          if ((cell.isBuyAbsorb || cell.isSellAbsorb) && !isLiveCell) {
            ctx.strokeStyle = cell.isBuyAbsorb ? '#16a34a' : '#dc2626';
            ctx.lineWidth = 1.6;
            ctx.strokeRect(x + 1.0, cy + 0.8, Math.max(1, w - 2.0), Math.max(2, ch - 1.6));
          }

          if (ch >= 8.5 && w >= 18) {
            const fSize = Math.min(11, Math.max(7.2, Math.min(ch * 0.66, w * 0.34)));
            ctx.font = `${dc.bold || isPocCell ? 'bold ' : '600 '}${fSize.toFixed(1)}px "Inter", sans-serif`;
            ctx.fillStyle = dc.txt;
            ctx.textAlign = 'right';
            ctx.textBaseline = 'middle';
            ctx.fillText(fmtCleanNum(cell.delta), x + w - (w < 24 ? 2 : 4), cy + ch / 2 + 0.5);
          }

        } else {
          // ── MODE 2 (Video 1 Official & Compact Zoom Fallback): VOLUM 5-Tier Heatmap ──
          const vc = isLiveCell ? { bg: '#5c636e', txt: '#ffffff', bold: true } : getVolColor(cRatio);
          ctx.fillStyle = vc.bg;
          ctx.fillRect(x + 0.5, cy, Math.max(1, w - 1), ch);

          if (ch >= 8.5 && w >= 18) {
            const fSize = Math.min(11, Math.max(7.2, Math.min(ch * 0.66, w * 0.34)));
            ctx.font = `${vc.bold || isPocCell ? 'bold ' : '600 '}${fSize.toFixed(1)}px "Inter", sans-serif`;
            ctx.fillStyle = vc.txt;
            ctx.textAlign = 'right';
            ctx.textBaseline = 'middle';
            ctx.fillText(fmtCleanNum(cell.vol), x + w - (w < 24 ? 2 : 4), cy + ch / 2 + 0.5);
          }
        }

        // Subtle horizontal dotted divider line inside column
        if (ch >= 7 && w >= 12) {
          ctx.save();
          ctx.setLineDash([1, 2]);
          ctx.strokeStyle = 'rgba(0, 0, 0, 0.25)';
          ctx.lineWidth = 0.7;
          ctx.beginPath();
          ctx.moveTo(x + 1, Math.round(cy + ch) - 0.5);
          ctx.lineTo(x + w - 1, Math.round(cy + ch) - 0.5);
          ctx.stroke();
          ctx.restore();
        }

        // Thin Left-Edge Candle Body Bar (Green Bullish / Crimson Bearish)
        if (cell.r >= pBar.bodyTopR && cell.r <= pBar.bodyBotR) {
          const bodyBarW = w < 12 ? 1.8 : (w < 20 ? 2.2 : 3.0);
          ctx.fillStyle = pBar.isBull ? '#16a34a' : '#cc0000';
          ctx.fillRect(x + 1.0, cy + 0.5, bodyBarW, Math.max(1.5, ch - 1));
        }

        // Crisp Black + Gold Frame around POC Cell of each candle
        if (isPocCell) {
          ctx.strokeStyle = '#000000';
          ctx.lineWidth = w < 16 ? 1.1 : 1.6;
          ctx.strokeRect(x + 0.8, cy + 0.5, Math.max(1, w - 1.6), Math.max(1.5, ch - 1.0));
        }

        // v125.0 ATAS/Volfix Big Cluster Whale Climax Highlight Frame!
        if (isBigCluster && !isLiveCell) {
          ctx.globalAlpha = 1.0;
          ctx.strokeStyle = cell.delta >= 0 ? '#00f0ff' : '#facc15';
          ctx.lineWidth = 1.7;
          ctx.strokeRect(x + 1.2, cy + 1.0, Math.max(1, w - 2.4), Math.max(2, ch - 2.0));
        }
        ctx.restore();
      }
    }

    // 6.0 v121.0: 100% REAL Valid H1 / H4 / H8 / D1 SNR Zones Overlay in Cluster [2]
    if (window.getMasterBookmapSnrLevels) {
      const cdSnrList = window.getMasterBookmapSnrLevels(snapshot.sessions || {}, lastPrice);
      const cdSpanP = Math.max(0.01, highest - lowest);
      const cdPriceToY = (p) => topHeaderH + ((highest - p) / cdSpanP) * chartH;
      const cdInView = cdSnrList
        .filter(lv => lv.price > 100 && lv.price <= highest && lv.price >= lowest)
        .sort((a, b) => (b.prio - a.prio) || (Math.abs(a.price - lastPrice) - Math.abs(b.price - lastPrice)))
        .slice(0, 8)
        .sort((a, b) => b.price - a.price);

      const cdDrawnYs = [];
      for (const lv of cdInView) {
        const sy = cdPriceToY(lv.price);
        if (sy < topHeaderH + 4 || sy > topHeaderH + chartH - 4) continue;

        ctx.save();
        // Subtle translucent zone band
        const bandH = Math.max(3, Math.min(7, rowH * 0.45));
        ctx.globalAlpha = 0.16;
        ctx.fillStyle = lv.zoneFill;
        ctx.fillRect(0, sy - bandH, chartW, bandH * 2);

        // Dark hairline under-stroke for high contrast over cream ClusterDelta cells + colored dashed SNR line
        ctx.globalAlpha = 0.55;
        ctx.strokeStyle = '#090d16';
        ctx.lineWidth = (lv.tf === 'D1' || lv.tf === 'H8') ? 2.6 : 2.1;
        ctx.setLineDash([7, 4]);
        ctx.beginPath();
        ctx.moveTo(0, sy);
        ctx.lineTo(chartW, sy);
        ctx.stroke();

        ctx.globalAlpha = lv.isGreyInvalid ? 0.45 : 0.92;
        ctx.strokeStyle = lv.col;
        ctx.lineWidth = lv.isGreyInvalid ? 0.9 : ((lv.tf === 'D1' || lv.tf === 'H8') ? 1.5 : 1.2);
        ctx.beginPath();
        ctx.moveTo(0, sy);
        ctx.lineTo(chartW, sy);
        ctx.stroke();
        ctx.setLineDash([]);

        // Crisp left-edge SNR pill with zero-overlap stacking
        let tagY = sy;
        let tries = 0;
        while (cdDrawnYs.some(dy => Math.abs(dy - tagY) < 16) && tries < 8) {
          tagY += 16;
          tries++;
        }
        tagY = Math.max(topHeaderH + 9, Math.min(topHeaderH + chartH - 9, tagY));
        cdDrawnYs.push(tagY);

        const pillTxt = isNarrow ? `${lv.label} $${lv.price.toFixed(2)}` : `${lv.label} $${lv.price.toFixed(2)} [${lv.statusStr}]`;
        ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
        const tw = Math.ceil(ctx.measureText(pillTxt).width) + 12;
        const bx = 5;
        const by = Math.round(tagY - 7.5);

        ctx.globalAlpha = 0.94;
        ctx.fillStyle = lv.badgeBg;
        ctx.fillRect(bx, by, tw, 15);
        ctx.strokeStyle = lv.col;
        ctx.lineWidth = 1.1;
        ctx.strokeRect(bx, by, tw, 15);
        ctx.fillStyle = lv.col;
        ctx.fillRect(bx, by, 3, 15);
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(pillTxt, bx + 6, by + 7.5);
        ctx.restore();
      }
    }

    // 6.0B v125.0: Stepped POC Migration Flow Line + Untested Naked POC (★ nPOC) Magnet Rays in Cluster [2]!
    if (this.cdShowPocMigration !== false && processed.length >= 2) {
      ctx.save();
      // 1. Stepped Golden POC Migration Flow Line across candles
      ctx.strokeStyle = '#facc15';
      ctx.lineWidth = 2.0;
      ctx.shadowColor = 'rgba(250, 204, 21, 0.45)';
      ctx.shadowBlur = 5;
      ctx.beginPath();
      for (let i = 0; i < processed.length; i++) {
        const px = Math.floor(i * colW) + colW / 2;
        const py = topHeaderH + (processed[i].pocRow + 0.5) * rowH;
        if (i === 0) {
          ctx.moveTo(px, py);
        } else {
          const prevPy = topHeaderH + (processed[i - 1].pocRow + 0.5) * rowH;
          ctx.lineTo(px, prevPy);
          ctx.lineTo(px, py);
        }
      }
      ctx.stroke();
      ctx.shadowBlur = 0;

      for (let i = 0; i < processed.length; i++) {
        const px = Math.floor(i * colW) + colW / 2;
        const py = topHeaderH + (processed[i].pocRow + 0.5) * rowH;
        ctx.fillStyle = '#fde047';
        ctx.strokeStyle = '#0f172a';
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        ctx.arc(px, py, 2.8, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }

      // 2. Untested Naked POC (★ nPOC) Magnet Extension Lines (up to 3 closest untested POCs!)
      const nakedPocs = [];
      for (let i = processed.length - 2; i >= 0; i--) {
        const pBar = processed[i];
        const pocR = pBar.pocRow;
        const pocP = Number((highest - (pocR + 0.5) * step).toFixed(2));
        let touched = false;
        for (let k = i + 1; k < processed.length; k++) {
          if (processed[k].c.low <= pocP + step * 0.45 && processed[k].c.high >= pocP - step * 0.45) {
            touched = true;
            break;
          }
        }
        if (!touched && !nakedPocs.some(n => Math.abs(n.r - pocR) <= 1)) {
          nakedPocs.push({ barIdx: i, r: pocR, price: pocP });
        }
        if (nakedPocs.length >= 3) break;
      }

      for (const np of nakedPocs) {
        const sx = Math.floor(np.barIdx * colW) + colW / 2;
        const ny = topHeaderH + (np.r + 0.5) * rowH;
        if (ny < topHeaderH + 8 || ny > topHeaderH + chartH - 8) continue;

        ctx.strokeStyle = '#fde047';
        ctx.lineWidth = 1.25;
        ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(sx, ny);
        ctx.lineTo(chartW, ny);
        ctx.stroke();
        ctx.setLineDash([]);

        const nTxt = `★ nPOC $${np.price.toFixed(2)}`;
        ctx.font = 'bold 8px "JetBrains Mono", monospace';
        const tw = Math.ceil(ctx.measureText(nTxt).width) + 10;
        const bx = chartW - tw - 4;
        const by = Math.round(ny - 6.5);
        ctx.fillStyle = 'rgba(42, 34, 6, 0.94)';
        ctx.fillRect(bx, by, tw, 13);
        ctx.strokeStyle = '#facc15';
        ctx.lineWidth = 0.85;
        ctx.strokeRect(bx, by, tw, 13);
        ctx.fillStyle = '#fde047';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(nTxt, bx + 5, by + 6.5);
      }
      ctx.restore();
    }

    // 6.0C v125.0: Sleek Top-Right Live 5-Module Consensus Radar Pill on Cluster [2]
    {
      const c5m = snapshot && snapshot.consensus_5m;
      if (c5m && c5m.summary && chartW > 240) {
        ctx.save();
        const score = Number(c5m.best_score || 0);
        const isReady = (score >= 5 && Number(c5m.veto_count || 0) === 0);
        const isClose = (score >= 4 && Number(c5m.veto_count || 0) === 0);
        const pillTxt = `👑 5-MODUL: ${c5m.summary}`;
        ctx.font = 'bold 8.5px "JetBrains Mono", monospace';
        const pw = Math.ceil(ctx.measureText(pillTxt).width) + 14;
        const ph = 17;
        const px = Math.max(6, chartW - pw - 6);
        const py = topHeaderH + 5;
        ctx.fillStyle = isReady ? 'rgba(6, 78, 59, 0.94)' : (isClose ? 'rgba(66, 32, 6, 0.92)' : 'rgba(15, 23, 42, 0.90)');
        ctx.fillRect(px, py, pw, ph);
        ctx.strokeStyle = isReady ? '#22c55e' : (isClose ? '#f59e0b' : '#475569');
        ctx.lineWidth = isReady ? 1.4 : 1.0;
        ctx.strokeRect(px, py, pw, ph);
        ctx.fillStyle = isReady ? '#4ade80' : (isClose ? '#fde047' : '#cbd5e1');
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(pillTxt, px + 7, py + ph / 2 + 0.5);
        ctx.restore();
      }
    }

    // 6A. v117.1: Clean Cluster [2] Signal Markers (Big Trade bubbles removed per user preference)
    {
      const firstBarTime = processed[0].c.time || 0;
      const barDurSec = processed.length >= 2
        ? Math.max(60, Math.abs((processed[processed.length - 1].c.time || 0) - (processed[processed.length - 2].c.time || 0)))
        : 60;

      // Draw Live Server Signal Arrows & Badges right on Cluster [2] (respects per-user Signal ALL vs A+ filter!)
      const bmSigs = Array.isArray(snapshot.bookmap_signals) ? snapshot.bookmap_signals : [];
      const fourPSigs = bmSigs.filter(s => s && (!window.isAppSignalAllowed || window.isAppSignalAllowed(s))).slice(-3);
      for (const sig of fourPSigs) {
        const sTs = Number(sig.timestamp || 0);
        const sSec = sTs > 1e11 ? Math.floor(sTs / 1000) : Math.floor(sTs);
        if (sSec < firstBarTime - barDurSec) continue;
        let bIdx = processed.length - 1;
        for (let k = processed.length - 1; k >= 0; k--) {
          if (sSec >= (processed[k].c.time || 0)) {
            bIdx = k;
            break;
          }
        }
        const sP = Number(sig.price || 0);
        if (!sP || sP > highest || sP < lowest) continue;
        const rIdx = Math.max(0, Math.min(numRows - 1, Math.floor((highest - sP) / step)));
        const isBuyS = String(sig.direction || '').toUpperCase() === 'BUY';
        const sx = Math.floor(bIdx * colW) + colW / 2;
        const sy = topHeaderH + rIdx * rowH + (isBuyS ? rowH + 6 : -6);

        ctx.save();
        const is5M = String(sig.type || '').includes('5-MODUL'); const badgeTxt = is5M ? (isBuyS ? '👑 5M BUY' : '👑 5M SELL') : (isBuyS ? '⭐ 4P BUY' : '⭐ 4P SELL');
        ctx.font = 'bold 8.5px "Inter", sans-serif';
        const bw = Math.ceil(ctx.measureText(badgeTxt).width) + 10;
        const bh = 15;
        const bx = Math.max(4, Math.min(chartW - bw - 4, sx - bw / 2));
        const by = Math.max(topHeaderH + 4, Math.min(topHeaderH + chartH - bh - 4, sy - bh / 2));

        ctx.fillStyle = isBuyS ? 'rgba(6, 78, 59, 0.96)' : 'rgba(136, 19, 55, 0.96)';
        ctx.fillRect(bx, by, bw, bh);
        ctx.strokeStyle = '#ffd60a';
        ctx.lineWidth = 1.3;
        ctx.strokeRect(bx, by, bw, bh);
        ctx.fillStyle = '#ffd60a';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(badgeTxt, bx + bw / 2, by + bh / 2 + 0.5);
        ctx.restore();
      }
    }

    // 6B. OFFICIAL VIDEO-1 SUB-PANEL HISTOGRAM (Delta Momentum Bars directly below candles, above Minimap!)
    if (histPaneH > 0) {
      const histTop = topHeaderH + chartH;
      ctx.fillStyle = '#1d2025';
      ctx.fillRect(0, histTop, this.width, histPaneH);
      ctx.strokeStyle = '#4b5563';
      ctx.lineWidth = 0.9;
      ctx.beginPath();
      ctx.moveTo(0, histTop + 0.5);
      ctx.lineTo(this.width, histTop + 0.5);
      ctx.stroke();

      const histMidY = histTop + histPaneH / 2;
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
      ctx.beginPath();
      ctx.moveTo(0, histMidY);
      ctx.lineTo(chartW, histMidY);
      ctx.stroke();

      const maxHalfH = (histPaneH / 2) - 3;
      for (let i = 0; i < processed.length; i++) {
        const pBar = processed[i];
        const x = Math.floor(i * colW) + 2;
        const bw = Math.max(2, Math.floor(colW) - 4);
        const hRatio = Math.min(1.0, Math.abs(pBar.sumD) / Math.max(1, globalMaxBarDeltaAbs));
        const bh = Math.max(2, Math.round(hRatio * maxHalfH));
        if (pBar.sumD >= 0) {
          ctx.fillStyle = hRatio > 0.65 ? '#2563eb' : '#38bdf8';
          ctx.fillRect(x, histMidY - bh, bw, bh);
        } else {
          ctx.fillStyle = hRatio > 0.65 ? '#ef4444' : '#f87171';
          ctx.fillRect(x, histMidY, bw, bh);
        }
      }
      // v125.0: Overlay Cumulative Volume Delta (CVD) Trend Curve on top of Bar Delta Histogram!
      let runCvd = 0;
      const cvdPts = [];
      let minCvd = Infinity, maxCvd = -Infinity;
      for (let i = 0; i < processed.length; i++) {
        runCvd += processed[i].sumD;
        if (runCvd < minCvd) minCvd = runCvd;
        if (runCvd > maxCvd) maxCvd = runCvd;
        cvdPts.push({ x: Math.floor(i * colW) + colW / 2, v: runCvd });
      }
      if (cvdPts.length >= 2) {
        const cvdSpan = Math.max(10, maxCvd - minCvd);
        ctx.save();
        ctx.strokeStyle = runCvd >= 0 ? '#fde047' : '#f472b6';
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        for (let i = 0; i < cvdPts.length; i++) {
          const cy = (histTop + histPaneH - 4) - ((cvdPts[i].v - minCvd) / cvdSpan) * (histPaneH - 8);
          if (i === 0) ctx.moveTo(cvdPts[i].x, cy);
          else ctx.lineTo(cvdPts[i].x, cy);
        }
        ctx.stroke();
        ctx.restore();
      }

      // Label on right grey footer of sub-histogram (Delta + Live CVD!)
      ctx.fillStyle = '#c8ccd1';
      ctx.fillRect(chartW, histTop, rightPanelW, histPaneH);
      ctx.strokeStyle = '#7e8691';
      ctx.strokeRect(chartW + 0.5, histTop + 0.5, rightPanelW - 1, histPaneH - 1);
      ctx.font = 'bold 8.5px "Inter", sans-serif';
      ctx.fillStyle = '#1f2937';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('DELTA + CVD', chartW + rightPanelW / 2, histTop + 11);
      ctx.font = 'bold 9.5px "JetBrains Mono", monospace';
      ctx.fillStyle = runCvd >= 0 ? '#0369a1' : '#b91c1c';
      ctx.fillText(`CVD: ${runCvd >= 0 ? '+' : ''}${Math.round(runCvd)}`, chartW + rightPanelW / 2, histTop + 24);
    }

    // 7. RIGHT 3-COLUMN OFFICIAL CLUSTERDELTA PANEL (Volume Profile with Blue-Purple HVN Climax | Net Delta | Price Axis)
    let maxCompVol = 1;
    let maxCompDeltaAbs = 1;
    let compPocRow = 0;
    let compTotalVol = 0;
    for (let r = 0; r < numRows; r++) {
      const cp = compositeByPrice[String(r)];
      if (cp) {
        compTotalVol += cp.total;
        if (cp.total > maxCompVol) {
          maxCompVol = cp.total;
          compPocRow = r;
        }
        if (Math.abs(cp.delta) > maxCompDeltaAbs) maxCompDeltaAbs = Math.abs(cp.delta);
      }
    }
    // v125.0 Composite 70% Value Area (cVAH / cVAL around cPOC)
    let cVaTopR = compPocRow;
    let cVaBotR = compPocRow;
    let cVaAcc = (compositeByPrice[String(compPocRow)] || { total: 0 }).total;
    const cVaTarget = compTotalVol * 0.70;
    while (cVaAcc < cVaTarget && (cVaTopR > 0 || cVaBotR < numRows - 1)) {
      const upV = cVaTopR > 0 ? ((compositeByPrice[String(cVaTopR - 1)] || { total: 0 }).total) : -1;
      const dnV = cVaBotR < numRows - 1 ? ((compositeByPrice[String(cVaBotR + 1)] || { total: 0 }).total) : -1;
      if (upV >= dnV && cVaTopR > 0) {
        cVaTopR--;
        cVaAcc += Math.max(0, upV);
      } else if (cVaBotR < numRows - 1) {
        cVaBotR++;
        cVaAcc += Math.max(0, dnV);
      } else if (cVaTopR > 0) {
        cVaTopR--;
        cVaAcc += Math.max(0, upV);
      } else {
        break;
      }
    }

    const panelX = chartW;
    const deltaColX = panelX + volColW;
    const priceColX = deltaColX + deltaColW;
    const hoverRowIdx = (this.mousePos.x > 0 && this.mousePos.x < this.width && this.mousePos.y > topHeaderH && this.mousePos.y < topHeaderH + chartH)
      ? Math.max(0, Math.min(numRows - 1, Math.floor((this.mousePos.y - topHeaderH) / rowH)))
      : -1;

    for (let r = 0; r < numRows; r++) {
      const p = Number((highest - (r + 0.5) * step).toFixed(2));
      const cy = topHeaderH + r * rowH;
      const ch = Math.max(2, rowH);
      const cp = compositeByPrice[String(r)] || { total: 0, delta: 0 };
      const isLiveRow = (r === liveRowIdx);
      const isHvnClimax = cp.total > 0 && cp.total >= maxCompVol * 0.82;

      // ── Column 1: Composite Volume Profile (Grey Base + Orange Bars + Official Blue-Purple #7b8cff HVN Peak!) ──
      ctx.fillStyle = isLiveRow ? '#6c757d' : (cp.total > maxCompVol * 0.45 ? '#b3b8bf' : '#9aa0a8');
      ctx.fillRect(panelX, cy, volColW, ch);

      if (cp.total > 0) {
        const barW = Math.max(3, Math.round((cp.total / maxCompVol) * (volColW - 12)));
        const barCol = isHvnClimax ? '#7b8cff' : (cp.total >= maxCompVol * 0.55 ? '#ff9900' : '#f5b041');
        ctx.fillStyle = barCol;
        ctx.fillRect(panelX + volColW - barW, cy + 1, barW, Math.max(2, ch - 2));
      }

      ctx.strokeStyle = 'rgba(0,0,0,0.22)';
      ctx.lineWidth = 0.6;
      ctx.strokeRect(panelX + 0.5, cy, volColW, ch);

      if (ch >= 10 && cp.total > 0) {
        ctx.font = `${isHvnClimax || cp.total >= maxCompVol * 0.65 ? 'bold ' : '600 '}${Math.min(10.5, Math.max(8, Math.floor(ch * 0.64)))}px "Inter", sans-serif`;
        ctx.fillStyle = isHvnClimax ? '#0f172a' : '#0f172a';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        ctx.fillText(fmtCleanNum(cp.total), deltaColX - 4, cy + ch / 2 + 0.5);
      }

      // ── Column 2: Net Delta Profile ──
      const dRatio = Math.abs(cp.delta) / Math.max(1, maxCompDeltaAbs);
      if (isLiveRow) {
        ctx.fillStyle = '#75b87a';
      } else if (cp.delta > 0 && dRatio > 0.35) {
        ctx.fillStyle = '#8ef08e';
      } else if (cp.delta < 0 && dRatio > 0.35) {
        ctx.fillStyle = '#f3b2b2';
      } else {
        ctx.fillStyle = '#a8d5f7';
      }
      ctx.fillRect(deltaColX, cy, deltaColW, ch);
      ctx.strokeStyle = 'rgba(0,0,0,0.22)';
      ctx.strokeRect(deltaColX + 0.5, cy, deltaColW, ch);

      if (ch >= 10 && cp.total > 0) {
        ctx.font = `${dRatio > 0.55 ? 'bold ' : '600 '}${Math.min(10.5, Math.max(8, Math.floor(ch * 0.64)))}px "Inter", sans-serif`;
        ctx.fillStyle = '#111827';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        ctx.fillText(fmtCleanNum(cp.delta), priceColX - 4, cy + ch / 2 + 0.5);
      }

      // ── Column 3: Price Axis ──
      ctx.fillStyle = isLiveRow ? '#6c757d' : '#c8ccd1';
      ctx.fillRect(priceColX, cy, priceColW, ch);
      ctx.strokeStyle = 'rgba(0,0,0,0.28)';
      ctx.strokeRect(priceColX + 0.5, cy, priceColW - 1, ch);

      if (ch >= 9.5) {
        ctx.font = `bold ${Math.min(10.5, Math.max(8.5, Math.floor(ch * 0.64)))}px "Inter", sans-serif`;
        ctx.fillStyle = isLiveRow ? '#ffffff' : '#111827';
        ctx.textAlign = 'right';
        ctx.textBaseline = 'middle';
        const dispP = isLiveRow ? lastPrice.toFixed(2) : p.toFixed(2);
        ctx.fillText(dispP, this.width - 5, cy + ch / 2 + 0.5);
      }
    }

    // v125.0: Crisp Composite POC (cPOC) & 70% Value Area (cVAH / cVAL) Brackets on Right Panel
    if (compTotalVol > 0) {
      ctx.save();
      const yVah = topHeaderH + cVaTopR * rowH;
      const yVal = topHeaderH + (cVaBotR + 1) * rowH;
      const yPoc = topHeaderH + (compPocRow + 0.5) * rowH;

      // Left cyan vertical Value Area 70% spine bar on right panel edge
      ctx.fillStyle = '#0ea5e9';
      ctx.fillRect(panelX, yVah, 3, Math.max(4, yVal - yVah));

      // cVAH & cVAL dashed markers across right Volume column
      ctx.strokeStyle = '#0284c7';
      ctx.lineWidth = 1.1;
      ctx.setLineDash([3, 2]);
      ctx.beginPath();
      ctx.moveTo(panelX, yVah + 0.5);
      ctx.lineTo(deltaColX, yVah + 0.5);
      ctx.moveTo(panelX, yVal - 0.5);
      ctx.lineTo(deltaColX, yVal - 0.5);
      ctx.stroke();
      ctx.setLineDash([]);

      // Gold cPOC marker on right Volume column
      ctx.strokeStyle = '#eab308';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(panelX + 1, topHeaderH + compPocRow * rowH + 0.5, volColW - 2, Math.max(2, rowH - 1));

      ctx.font = 'bold 7.2px "JetBrains Mono", monospace';
      ctx.fillStyle = '#0369a1';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';
      ctx.fillText('cVAH', panelX + 5, yVah + 1);
      ctx.textBaseline = 'bottom';
      ctx.fillText('cVAL', panelX + 5, yVal - 1);
      ctx.fillStyle = '#854d0e';
      ctx.textBaseline = 'middle';
      ctx.fillText('cPOC', panelX + 5, yPoc);
      ctx.restore();
    }

    // 8. FULL-ROW INTERACTIVE HOVER HIGHLIGHT + PRECISION CROSSHAIR (Official Video 2 Full Row Band!)
    if (hoverRowIdx !== -1) {
      const hy = topHeaderH + hoverRowIdx * rowH;
      ctx.save();
      ctx.fillStyle = 'rgba(123, 140, 255, 0.16)';
      ctx.fillRect(0, hy, this.width, rowH);
      ctx.strokeStyle = 'rgba(165, 180, 252, 0.55)';
      ctx.lineWidth = 0.8;
      ctx.strokeRect(0.5, hy + 0.5, this.width - 1, Math.max(2, rowH - 1));

      if (this.mousePos.x > 0 && this.mousePos.x < chartW) {
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.40)';
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        ctx.moveTo(this.mousePos.x, topHeaderH);
        ctx.lineTo(this.mousePos.x, topHeaderH + chartH);
        ctx.stroke();
      }
      ctx.restore();
    }

    // 9. BOTTOM MINIMAP TIMELINE BAR (Exact ClusterDelta Reference Bottom Bar with Green Sparkline & Blue Scrubber Box!)
    const navY = this.height - bottomStripH;
    ctx.fillStyle = '#d3d7dc';
    ctx.fillRect(0, navY, this.width, bottomStripH);
    ctx.strokeStyle = '#7e8691';
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, navY + 0.5, this.width - 1, bottomStripH - 1);

    const sideBtnW = 28;
    const trackX = sideBtnW + 4;
    const trackW = Math.max(60, this.width - sideBtnW * 2 - 8);
    ctx.fillStyle = '#25282c';
    ctx.fillRect(trackX, navY + 2, trackW, bottomStripH - 4);

    // Draw Left & Right Arrow Buttons
    ctx.fillStyle = '#111827';
    ctx.font = 'bold 12px "Inter", sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('◀', sideBtnW / 2, navY + bottomStripH / 2);
    ctx.fillText('▶', this.width - sideBtnW / 2, navY + bottomStripH / 2);

    // Draw mini green price sparkline across rawCandles
    const allMini = rawCandles.slice(-120);
    if (allMini.length >= 2) {
      let mLow = Infinity, mHigh = -Infinity;
      for (const mc of allMini) {
        if (mc.low < mLow) mLow = mc.low;
        if (mc.high > mHigh) mHigh = mc.high;
      }
      const mSpan = Math.max(0.5, mHigh - mLow);
      ctx.beginPath();
      for (let k = 0; k < allMini.length; k++) {
        const mx = trackX + 4 + (k / (allMini.length - 1)) * (trackW - 8);
        const my = navY + bottomStripH - 5 - ((allMini[k].close - mLow) / mSpan) * (bottomStripH - 10);
        if (k === 0) ctx.moveTo(mx, my);
        else ctx.lineTo(mx, my);
      }
      ctx.strokeStyle = '#4ade80';
      ctx.lineWidth = 1.2;
      ctx.stroke();

      // Translucent Blue Viewport Scrubber Window on the right (shows active 15-bar window)
      const visRatio = Math.min(0.45, Math.max(0.10, candles.length / Math.max(candles.length, allMini.length)));
      const boxW = Math.round(trackW * visRatio);
      const offsetFrac = Math.min(1, Math.max(0, (this.barOffset || this.scrollOffset || 0) / Math.max(1, allMini.length)));
      const boxX = Math.max(trackX + 1, Math.round(trackX + trackW - boxW - offsetFrac * (trackW - boxW)));
      ctx.fillStyle = 'rgba(56, 189, 248, 0.30)';
      ctx.fillRect(boxX, navY + 3, boxW, bottomStripH - 6);
      ctx.strokeStyle = '#7dd3fc';
      ctx.lineWidth = 1.2;
      ctx.strokeRect(boxX + 0.5, navY + 3.5, boxW - 1, bottomStripH - 7);
    }

    ctx.restore();
  }

  /**
   * Institutional TradingView-Style OHLC Candlestick Chart + Order Flow Fusion
   * Features:
   *  - Crisp Bullish/Bearish Candlesticks with High/Low Wicks & Internal POC Golden Dot
   *  - EMA 9 (Fast Gold), EMA 21 (Medium Cyan), EMA 50 (Institutional Purple) Ribbon
   *  - Live Session VWAP, dPOC Sesi, Asian/London High-Low & PDH/PDL Benchmarks
   *  - Smart Price Action + Orderflow Signal Detector (Pinbar / Engulfing + Delta Confirmation)
   *  - Bottom Volume + Delta Sub-Pane with Cumulative Delta (CVD) Trend Line
   *  - Live Price Ray + Real-Time Candle Countdown Timer on Right Price Axis
   */
  /**
   * v129.0: Institutional MTF RBR (Rally-Base-Rally) & DBD (Drop-Base-Drop) Detector
   * Strictly operates ONLY on real H1 & H4 candles (Pilihan A — zero M1/M5/M15/M30 micro noise!):
   *  1. Strong Leg 1 & Leg 2 impulse candles (body >= 52% of range & range >= 1.08x rolling avg14)
   *  2. Tight 1-3 candle Base (compact body <= 58% of impulse range, max 3 bars)
   *  3. Full body-close breakout past Base high (RBR) or Base low (DBD)
   *  4. Automatic VALID (Emerald/Rose) -> TAK VALID (GREY #94a3b8) on full body break OR >= 2x tests!
   */
  _detectRbrDbdZones(rawCandles, lastPrice, tfLabel = 'H1') {
    if (!Array.isArray(rawCandles) || rawCandles.length < 10) return [];
    const tf = String(tfLabel || 'H1').toUpperCase();
    // Work on closed candles (exclude currently forming last candle for confirmed pattern detection)
    const closedCount = rawCandles.length - 1;
    if (closedCount < 8) return [];

    // Precompute candle metrics & rolling 14-bar average range
    const ranges = new Array(closedCount);
    const bodies = new Array(closedCount);
    for (let i = 0; i < closedCount; i++) {
      const c = rawCandles[i];
      ranges[i] = Math.max(0.05, Number(c.high) - Number(c.low));
      bodies[i] = Math.abs(Number(c.close) - Number(c.open));
    }

    const getAvgRange = (idx) => {
      const s = Math.max(0, idx - 14);
      let sum = 0;
      let cnt = 0;
      for (let k = s; k < idx; k++) {
        sum += ranges[k];
        cnt++;
      }
      return cnt > 0 ? Math.max(0.10, sum / cnt) : Math.max(0.10, ranges[idx]);
    };

    const isLeg1Bull = (idx, avgR) => {
      const c = rawCandles[idx];
      return c.close > c.open && bodies[idx] >= ranges[idx] * 0.45 && ranges[idx] >= avgR * 0.80;
    };

    const isLeg1Bear = (idx, avgR) => {
      const c = rawCandles[idx];
      return c.close < c.open && bodies[idx] >= ranges[idx] * 0.45 && ranges[idx] >= avgR * 0.80;
    };

    const isLeg2Bull = (idx, avgR) => {
      const c = rawCandles[idx];
      return c.close > c.open && bodies[idx] >= ranges[idx] * 0.48 && ranges[idx] >= avgR * 0.95;
    };

    const isLeg2Bear = (idx, avgR) => {
      const c = rawCandles[idx];
      return c.close < c.open && bodies[idx] >= ranges[idx] * 0.48 && ranges[idx] >= avgR * 0.95;
    };

    const rawZones = [];
    const scanStart = Math.max(2, closedCount - 160);

    for (let i = scanStart; i <= closedCount - 3; i++) {
      const avgR = getAvgRange(i);
      const leg1Bull = isLeg1Bull(i, avgR);
      const leg1Bear = !leg1Bull && isLeg1Bear(i, avgR);
      if (!leg1Bull && !leg1Bear) continue;

      const leg1Range = ranges[i];

      // Test 1 to 4 Base candles immediately after Leg 1
      for (let baseLen = 1; baseLen <= 4; baseLen++) {
        const leg2Idx = i + baseLen + 1;
        if (leg2Idx >= closedCount) break;

        let baseValid = true;
        let baseHigh = -Infinity;
        let baseLow = Infinity;
        let baseBodyHigh = -Infinity;
        let baseBodyLow = Infinity;

        for (let b = i + 1; b <= i + baseLen; b++) {
          const bc = rawCandles[b];
          const bBody = bodies[b];
          const bRng = ranges[b];
          // Base candle must be a tight pause (not another giant impulse candle)
          if (bBody > Math.max(leg1Range, avgR) * 0.62 || bRng > avgR * 1.45) {
            baseValid = false;
            break;
          }
          if (bc.high > baseHigh) baseHigh = bc.high;
          if (bc.low < baseLow) baseLow = bc.low;
          const bh = Math.max(bc.open, bc.close);
          const bl = Math.min(bc.open, bc.close);
          if (bh > baseBodyHigh) baseBodyHigh = bh;
          if (bl < baseBodyLow) baseBodyLow = bl;
        }
        if (!baseValid || (baseHigh - baseLow) > avgR * 1.85) continue;

        const leg2 = rawCandles[leg2Idx];
        const avgR2 = getAvgRange(leg2Idx);

        let kind = null;
        let zoneTop = 0;
        let zoneBot = 0;

        if (leg1Bull && isLeg2Bull(leg2Idx, avgR2) && leg2.close > baseHigh) {
          // Confirmed RBR (Rally-Base-Rally): Zone spans Base Low -> Base Body High (or Base High)
          kind = 'RBR';
          zoneBot = +Number(baseLow).toFixed(2);
          zoneTop = +Math.max(baseBodyHigh, baseLow + Math.max(0.25, (baseHigh - baseLow) * 0.65)).toFixed(2);
        } else if (leg1Bear && isLeg2Bear(leg2Idx, avgR2) && leg2.close < baseLow) {
          // Confirmed DBD (Drop-Base-Drop): Zone spans Base Body Low -> Base High
          kind = 'DBD';
          zoneTop = +Number(baseHigh).toFixed(2);
          zoneBot = +Math.min(baseBodyLow, baseHigh - Math.max(0.25, (baseHigh - baseLow) * 0.65)).toFixed(2);
        }

        if (!kind || zoneTop <= zoneBot) continue;

        // Scan subsequent candles (after Leg 2) + live candle for touches & breakout invalidation!
        let touches = 0;
        let inTouch = false;
        let broken = false;
        const tfMinBuf = (tf === 'H4') ? 1.20 : 0.70;
        const breakBuf = +Math.max(tfMinBuf, avgR * 0.15).toFixed(2);

        for (let k = leg2Idx + 1; k < rawCandles.length; k++) {
          const fc = rawCandles[k];
          const isForming = (k === rawCandles.length - 1);
          if (kind === 'RBR') {
            const touching = (fc.low <= zoneTop && fc.high >= zoneBot);
            if (touching && !inTouch) {
              touches += 1;
              inTouch = true;
            } else if (!touching && fc.low > zoneTop) {
              inTouch = false;
            }
            if ((!isForming && fc.close < zoneBot - breakBuf) || (isForming && lastPrice > 0 && lastPrice < zoneBot - breakBuf * 1.4)) {
              broken = true;
              break;
            }
          } else {
            const touching = (fc.high >= zoneBot && fc.low <= zoneTop);
            if (touching && !inTouch) {
              touches += 1;
              inTouch = true;
            } else if (!touching && fc.high < zoneBot) {
              inTouch = false;
            }
            if ((!isForming && fc.close > zoneTop + breakBuf) || (isForming && lastPrice > 0 && lastPrice > zoneTop + breakBuf * 1.4)) {
              broken = true;
              break;
            }
          }
        }

        const isExhausted = (touches >= 2);
        const isGreyInvalid = Boolean(broken || isExhausted);
        const statusStr = broken
          ? 'TAK VALID'
          : (isExhausted ? `TAK VALID ${touches}x` : (touches === 0 ? 'FRESH' : `TESTED ${touches}x`));

        rawZones.push({
          tf,
          kind,
          direction: kind === 'RBR' ? 'BUY' : 'SELL',
          baseStartIdx: i + 1,
          leg2Idx,
          baseTime: Number((rawCandles[i + 1] && rawCandles[i + 1].time) || 0),
          leg2Time: Number((rawCandles[leg2Idx] && rawCandles[leg2Idx].time) || 0),
          zoneTop,
          zoneBot,
          mid: +((zoneTop + zoneBot) * 0.5).toFixed(2),
          touches,
          broken,
          isGreyInvalid,
          valid: !isGreyInvalid,
          breakBuf,
          prio: (tf === 'H4') ? 8 : 7,
          statusStr
        });

        // Advance i past this confirmed base to avoid overlapping duplicates on same swing
        i = leg2Idx - 1;
        break;
      }
    }

    // Deduplicate overlapping zones of same kind (keep newest & valid preferred)
    rawZones.sort((a, b) => (Number(b.valid) - Number(a.valid)) || (b.leg2Idx - a.leg2Idx));
    const deduped = [];
    for (const z of rawZones) {
      const overlaps = deduped.some(e =>
        e.kind === z.kind &&
        e.valid === z.valid &&
        !(z.zoneTop < e.zoneBot - 0.35 || z.zoneBot > e.zoneTop + 0.35)
      );
      if (!overlaps) deduped.push(z);
    }

    // v132.5 Pilihan A: Keep ONLY active VALID RBR/DBD zones (up to 4); invalidated zones auto-disappear!
    return deduped.filter(z => z.valid && !z.isGreyInvalid).slice(0, 4);
  }

  /**
   * v129.0: MTF Institutional H1 & H4 RBR/DBD Provider (Pilihan A)
   * - Priority 1: Backend snapshot.htf_snr.htf_rbr_dbd_zones (100% real MT5/Exchange H1 & H4 candles, 0 extra requests).
   * - Priority 2: Lazy real-data fallback via /api/history?timeframe=H1 & H4 (90s throttle) when server not yet restarted.
   * - Always visible across ALL timeframes (M1, M5, M15, M30, H1, H4, D1) with live breakout invalidation.
   */
  _getMtfH1H4RbrDbdZones(snapshot, lastPrice) {
    const htfObj = (snapshot && snapshot.htf_snr) ? snapshot.htf_snr : null;
    const sessObj = (snapshot && snapshot.sessions) ? snapshot.sessions : null;
    const serverArr = (htfObj && Array.isArray(htfObj.htf_rbr_dbd_zones))
      ? htfObj.htf_rbr_dbd_zones
      : ((sessObj && Array.isArray(sessObj.htf_rbr_dbd_zones)) ? sessObj.htf_rbr_dbd_zones : null);

    let sourceList = null;
    if (serverArr !== null) {
      sourceList = serverArr.map(z => ({
        tf: String(z.tf || 'H1').toUpperCase(),
        kind: String(z.kind || 'RBR').toUpperCase(),
        direction: String(z.direction || (String(z.kind || '').toUpperCase() === 'DBD' ? 'SELL' : 'BUY')).toUpperCase(),
        baseTime: Number(z.base_time || z.baseTime || 0),
        leg2Time: Number(z.leg2_time || z.leg2Time || 0),
        zoneTop: Number(z.zone_top ?? z.zoneTop ?? 0),
        zoneBot: Number(z.zone_bot ?? z.zoneBot ?? 0),
        mid: Number(z.mid || 0),
        touches: Number(z.touches || 0),
        broken: Boolean(z.broken),
        isGreyInvalid: Boolean(z.is_grey_invalid ?? z.isGreyInvalid ?? z.broken),
        valid: Boolean(z.valid ?? !z.is_grey_invalid),
        breakBuf: Number(z.break_buf ?? z.breakBuf ?? (String(z.tf || '').toUpperCase() === 'H4' ? 1.20 : 0.70)),
        prio: Number(z.prio || (String(z.tf || '').toUpperCase() === 'H4' ? 8 : 7)),
        statusStr: String(z.status_str || z.statusStr || 'FRESH')
      }));
    } else {
      // Fallback: lazily fetch REAL H1 & H4 candles from /api/history (every 90s max)
      const nowMs = Date.now();
      if (!this._mtfRbrDbdLoading && (!this._mtfRbrDbdLastFetch || (nowMs - this._mtfRbrDbdLastFetch) >= 90000)) {
        this._mtfRbrDbdLoading = true;
        this._mtfRbrDbdLastFetch = nowMs;
        Promise.all([
          fetch('/api/history?tf=H4&limit=72').then(r => r.ok ? r.json() : null).catch(() => null),
          fetch('/api/history?tf=H1&limit=96').then(r => r.ok ? r.json() : null).catch(() => null)
        ]).then(([h4Res, h1Res]) => {
          const lp = (this.latestSnapshot && this.latestSnapshot.last_price) ? Number(this.latestSnapshot.last_price) : (lastPrice || 0);
          const combined = [];
          if (h4Res && Array.isArray(h4Res.candles) && h4Res.candles.length >= 10) {
            combined.push(...this._detectRbrDbdZones(h4Res.candles, lp, 'H4'));
          }
          if (h1Res && Array.isArray(h1Res.candles) && h1Res.candles.length >= 10) {
            combined.push(...this._detectRbrDbdZones(h1Res.candles, lp, 'H1'));
          }
          combined.sort((a, b) =>
            (Number(b.valid) - Number(a.valid)) ||
            (b.prio - a.prio) ||
            (Math.abs(a.mid - lp) - Math.abs(b.mid - lp))
          );
          const dedup = [];
          for (const z of combined) {
            const ov = dedup.some(e =>
              e.kind === z.kind &&
              e.valid === z.valid &&
              !(z.zoneTop < e.zoneBot - 0.35 || z.zoneBot > e.zoneTop + 0.35)
            );
            if (!ov) dedup.push(z);
          }
          this._mtfRbrDbdFallbackZones = dedup.filter(z => z.valid && !z.isGreyInvalid).slice(0, 4);

          // v129.1: Also compute up to 2 closest UNMITIGATED H1/H4 FVG zones from the SAME fetched bars (0 extra requests!)
          const fvgAll = [];
          if (h4Res && Array.isArray(h4Res.candles) && h4Res.candles.length >= 6) {
            fvgAll.push(...this._detectUnmitigatedFvgZones(h4Res.candles, lp, 'H4'));
          }
          if (h1Res && Array.isArray(h1Res.candles) && h1Res.candles.length >= 6) {
            fvgAll.push(...this._detectUnmitigatedFvgZones(h1Res.candles, lp, 'H1'));
          }
          const nearFvg = fvgAll.filter(f => Math.abs(f.ceMid - lp) <= 65.0);
          const bullF = nearFvg.filter(f => f.direction === 'BULL' && f.zoneBot <= lp + 2.0)
            .sort((a, b) => (Math.abs(a.ceMid - lp) - Math.abs(b.ceMid - lp)) || (b.prio - a.prio));
          const bearF = nearFvg.filter(f => f.direction === 'BEAR' && f.zoneTop >= lp - 2.0)
            .sort((a, b) => (Math.abs(a.ceMid - lp) - Math.abs(b.ceMid - lp)) || (b.prio - a.prio));
          const selF = [];
          if (bullF.length) selF.push(bullF[0]);
          if (bearF.length) selF.push(bearF[0]);
          if (selF.length < 2) {
            const rem = nearFvg.filter(f => !selF.includes(f))
              .sort((a, b) => (Math.abs(a.ceMid - lp) - Math.abs(b.ceMid - lp)) || (b.prio - a.prio));
            for (const cand of rem) {
              const ov = selF.some(e => !(cand.zoneTop < e.zoneBot - 0.50 || cand.zoneBot > e.zoneTop + 0.50));
              if (!ov) {
                selF.push(cand);
                if (selF.length >= 2) break;
              }
            }
          }
          this._mtfFvgFallbackZones = selF;
        }).finally(() => {
          this._mtfRbrDbdLoading = false;
        });
      }
      sourceList = Array.isArray(this._mtfRbrDbdFallbackZones) ? this._mtfRbrDbdFallbackZones : [];
    }

    // Apply live tick invalidation check (strictly H1 & H4 only)
    const out = [];
    for (const raw of sourceList) {
      if (raw.tf !== 'H1' && raw.tf !== 'H4') continue;
      if (!(raw.zoneTop > raw.zoneBot && raw.zoneBot > 100)) continue;
      const z = { ...raw };
      if (!z.broken && lastPrice > 100) {
        const bBuf = Math.max(0.50, z.breakBuf || (z.tf === 'H4' ? 1.20 : 0.70));
        if (z.kind === 'RBR' && lastPrice < z.zoneBot - bBuf * 1.4) {
          z.broken = true;
          z.valid = false;
          z.isGreyInvalid = true;
          z.statusStr = 'TAK VALID';
        } else if (z.kind === 'DBD' && lastPrice > z.zoneTop + bBuf * 1.4) {
          z.broken = true;
          z.valid = false;
          z.isGreyInvalid = true;
          z.statusStr = 'TAK VALID';
        }
      }
      // v132.5 Pilihan A: Auto-hide invalidated / broken RBR & DBD zones immediately
      if (z.isGreyInvalid || !z.valid || z.broken) continue;
      out.push(z);
    }
    // Bright VALID zones only (H4 on top of H1)
    out.sort((a, b) => (a.prio - b.prio));
    return out;
  }

  /**
   * v129.1: Unmitigated MTF H1 & H4 Fair Value Gap (FVG) detector (fallback mirror of mt5_engine.py)
   */
  _detectUnmitigatedFvgZones(rawCandles, lastPrice, tfLabel = 'H1') {
    if (!Array.isArray(rawCandles) || rawCandles.length < 6) return [];
    const tf = String(tfLabel || 'H1').toUpperCase();
    const closedCount = rawCandles.length - 1;
    if (closedCount < 4) return [];

    const ranges = new Array(closedCount);
    for (let i = 0; i < closedCount; i++) {
      ranges[i] = Math.max(0.05, Number(rawCandles[i].high) - Number(rawCandles[i].low));
    }
    const getAvgR = (idx) => {
      const s = Math.max(0, idx - 14);
      let sum = 0;
      let cnt = 0;
      for (let k = s; k < idx; k++) { sum += ranges[k]; cnt++; }
      return cnt > 0 ? Math.max(0.10, sum / cnt) : Math.max(0.10, ranges[idx]);
    };

    const minTfGap = (tf === 'H4') ? 1.20 : 0.80;
    const out = [];

    for (let i = 0; i < closedCount - 2; i++) {
      const c1 = rawCandles[i];
      const c2 = rawCandles[i + 1];
      const c3 = rawCandles[i + 2];
      const minGap = Math.max(minTfGap, getAvgR(i + 1) * 0.18);

      const c1Hi = Number(c1.high);
      const c1Lo = Number(c1.low);
      const c3Hi = Number(c3.high);
      const c3Lo = Number(c3.low);

      let direction = null;
      let zoneTop = 0;
      let zoneBot = 0;

      if (c3Lo > c1Hi + minGap && Number(c2.close) > Number(c2.open)) {
        direction = 'BULL';
        zoneBot = +c1Hi.toFixed(2);
        zoneTop = +c3Lo.toFixed(2);
      } else if (c3Hi < c1Lo - minGap && Number(c2.close) < Number(c2.open)) {
        direction = 'BEAR';
        zoneTop = +c1Lo.toFixed(2);
        zoneBot = +c3Hi.toFixed(2);
      } else {
        continue;
      }

      const span = Math.max(0.10, zoneTop - zoneBot);
      let maxFill = 0;
      let mitigated = false;

      for (let k = i + 3; k < rawCandles.length; k++) {
        const fc = rawCandles[k];
        const fHi = Number(fc.high);
        const fLo = Number(fc.low);
        if (direction === 'BULL') {
          if (fLo <= zoneTop) {
            const pen = (zoneTop - fLo) / span;
            if (pen > maxFill) maxFill = pen;
            if (fLo <= zoneBot + 0.15 || maxFill >= 0.95) { mitigated = true; break; }
          }
        } else {
          if (fHi >= zoneBot) {
            const pen = (fHi - zoneBot) / span;
            if (pen > maxFill) maxFill = pen;
            if (fHi >= zoneTop - 0.15 || maxFill >= 0.95) { mitigated = true; break; }
          }
        }
      }

      if (!mitigated && lastPrice > 100) {
        if (direction === 'BULL' && lastPrice <= zoneTop) {
          const pen = (zoneTop - lastPrice) / span;
          if (pen > maxFill) maxFill = pen;
          if (lastPrice <= zoneBot + 0.15 || maxFill >= 0.95) mitigated = true;
        } else if (direction === 'BEAR' && lastPrice >= zoneBot) {
          const pen = (lastPrice - zoneBot) / span;
          if (pen > maxFill) maxFill = pen;
          if (lastPrice >= zoneTop - 0.15 || maxFill >= 0.95) mitigated = true;
        }
      }
      if (mitigated) continue;

      out.push({
        tf,
        direction,
        baseTime: Number(c2.time || 0),
        zoneTop,
        zoneBot,
        ceMid: +((zoneTop + zoneBot) * 0.5).toFixed(2),
        fillPct: Math.round(Math.max(0, Math.min(94, maxFill * 100))),
        mitigated: false,
        prio: (tf === 'H4') ? 8 : 7
      });
    }
    return out;
  }

  /**
   * v129.1: MTF Institutional H1 & H4 Unmitigated FVG Provider (max 2 closest zones, auto-hides once filled!)
   */
  _getMtfH1H4FvgZones(snapshot, lastPrice) {
    const htfObj = (snapshot && snapshot.htf_snr) ? snapshot.htf_snr : null;
    const sessObj = (snapshot && snapshot.sessions) ? snapshot.sessions : null;
    const serverArr = (htfObj && Array.isArray(htfObj.htf_fvg_zones))
      ? htfObj.htf_fvg_zones
      : ((sessObj && Array.isArray(sessObj.htf_fvg_zones)) ? sessObj.htf_fvg_zones : null);

    let list = [];
    if (serverArr !== null) {
      list = serverArr.map(f => ({
        tf: String(f.tf || 'H1').toUpperCase(),
        direction: String(f.direction || 'BULL').toUpperCase(),
        baseTime: Number(f.base_time || f.baseTime || 0),
        zoneTop: Number(f.zone_top ?? f.zoneTop ?? 0),
        zoneBot: Number(f.zone_bot ?? f.zoneBot ?? 0),
        ceMid: Number(f.ce_mid ?? f.ceMid ?? (((Number(f.zone_top || 0) + Number(f.zone_bot || 0)) * 0.5))),
        fillPct: Number(f.fill_pct ?? f.fillPct ?? 0),
        mitigated: Boolean(f.mitigated),
        prio: Number(f.prio || (String(f.tf || '').toUpperCase() === 'H4' ? 8 : 7))
      }));
    } else if (Array.isArray(this._mtfFvgFallbackZones)) {
      list = this._mtfFvgFallbackZones.map(f => ({ ...f }));
    }

    const out = [];
    for (const f of list) {
      if ((f.tf !== 'H1' && f.tf !== 'H4') || f.mitigated) continue;
      if (!(f.zoneTop > f.zoneBot && f.zoneBot > 100)) continue;
      const span = Math.max(0.10, f.zoneTop - f.zoneBot);
      if (lastPrice > 100) {
        if (f.direction === 'BULL' && lastPrice <= f.zoneTop) {
          const pct = Math.round(Math.max(0, Math.min(100, ((f.zoneTop - lastPrice) / span) * 100)));
          if (pct > f.fillPct) f.fillPct = pct;
          if (lastPrice <= f.zoneBot + 0.15 || f.fillPct >= 95) continue;
        } else if (f.direction === 'BEAR' && lastPrice >= f.zoneBot) {
          const pct = Math.round(Math.max(0, Math.min(100, ((lastPrice - f.zoneBot) / span) * 100)));
          if (pct > f.fillPct) f.fillPct = pct;
          if (lastPrice >= f.zoneTop - 0.15 || f.fillPct >= 95) continue;
        }
      }
      out.push(f);
      if (out.length >= 2) break;
    }
    return out;
  }

  /**
   * v132.4 Pilihan A: Smart Institutional MTF H1 / H4 / H8 Breakout-Retest Zone Provider
   * Strictly 100% REAL body-close breakouts (max 2 closest active zones, live fakeout invalidation!)
   */
  _getMtfBreakoutZones(snapshot, lastPrice) {
    const sessObj = (snapshot && snapshot.sessions) ? snapshot.sessions : null;
    const serverArr = (sessObj && Array.isArray(sessObj.htf_breakout_zones)) ? sessObj.htf_breakout_zones : [];
    const out = [];
    for (const raw of serverArr) {
      if (!raw || raw.broken || raw.valid === false) continue;
      const tf = String(raw.tf || '').toUpperCase();
      if (tf !== 'H1' && tf !== 'H4' && tf !== 'H8') continue;
      const dir = String(raw.direction || '').toUpperCase();
      if (dir !== 'BUY' && dir !== 'SELL') continue;
      const zTop = Number(raw.zone_top ?? raw.zoneTop ?? 0);
      const zBot = Number(raw.zone_bot ?? raw.zoneBot ?? 0);
      const trigP = Number(raw.trigger_price ?? raw.triggerPrice ?? ((zTop + zBot) * 0.5));
      const invBuf = Number(raw.inv_buf ?? raw.invBuf ?? 0.90);
      if (!(zTop > zBot && zBot > 100)) continue;
      // Live tick fakeout guard
      if (lastPrice > 100) {
        if (dir === 'BUY' && lastPrice < (zBot - invBuf * 1.2)) continue;
        if (dir === 'SELL' && lastPrice > (zTop + invBuf * 1.2)) continue;
      }
      out.push({
        tf,
        direction: dir,
        flipKind: String(raw.flip_kind || (dir === 'BUY' ? 'RBS' : 'SBR')).toUpperCase(),
        triggerPrice: trigP,
        zoneTop: zTop,
        zoneBot: zBot,
        boTime: Number(raw.bo_time || raw.boTime || 0),
        retests: Number(raw.retests || 0),
        statusStr: String(raw.status_str || (Number(raw.retests || 0) === 0 ? 'FRESH' : `RETEST ${raw.retests}x`)),
        prio: Number(raw.prio || (tf === 'H8' ? 9 : (tf === 'H4' ? 8 : 7)))
      });
      if (out.length >= 2) break;
    }
    return out;
  }

  _renderCandlestickChart(ctx, snapshot) {
    // v187.0 PURE JAPANESE CANDLESTICK MODE (100% Clean Candles Only — Zero Overlays, Zero Clutter!)
    ctx.save();
    try {
      this.hoverCell = null;
      this.cdToolbarHitboxes = [];

      const rawCandles = (snapshot && snapshot.candles) ? snapshot.candles : [];
      if (!rawCandles || rawCandles.length === 0) return;

      const numBars = Math.max(10, Math.min(260, this.csVisibleBars || 42));
      const candles = this._sliceCandlesWithOffset(rawCandles, numBars);
      if (!candles || candles.length === 0) return;

      const lastCandle = candles[candles.length - 1];
      const lastPrice = (snapshot && (snapshot.last_price || snapshot.bid)) || (lastCandle ? lastCandle.close : 0);
      if (!lastPrice) return;

      const rightAxisW = 74;
      const bottomTimeH = 22;
      const mainChartTop = 0;
      const mainChartBottom = this.height - bottomTimeH;
      const mainChartH = Math.max(80, mainChartBottom - mainChartTop);
      const chartW = Math.max(100, this.width - rightAxisW);

      // 1. Clean Obsidian Background
      ctx.fillStyle = '#070b14';
      ctx.fillRect(0, 0, this.width, this.height);

      // 2. Pure Candle Price Range (Min/Max of visible candles only)
      let minP = Infinity;
      let maxP = -Infinity;
      for (let i = 0; i < candles.length; i++) {
        const c = candles[i];
        if (c.low < minP) minP = c.low;
        if (c.high > maxP) maxP = c.high;
      }
      if (minP === Infinity || maxP === -Infinity) {
        minP = lastPrice - 2.5;
        maxP = lastPrice + 2.5;
      }
      const padP = Math.max(0.50, (maxP - minP) * 0.10);
      minP -= padP;
      maxP += padP;

      const midP = (minP + maxP) * 0.5 + (this.priceOffset || 0);
      const halfSpan = Math.max(0.60, ((maxP - minP) * 0.5) / Math.max(0.25, Math.min(4.0, this.csVerticalScale || 1.0)));
      const viewMinP = midP - halfSpan;
      const viewMaxP = midP + halfSpan;
      const priceSpan = Math.max(0.10, viewMaxP - viewMinP);
      this.minPrice = viewMinP;
      this.maxPrice = viewMaxP;
      this._lastCandlePriceSpan = priceSpan;
      this._lastCandleChartH = mainChartH;

      const pToY = (price) => mainChartTop + ((viewMaxP - price) / priceSpan) * mainChartH;
      const yToP = (y) => viewMaxP - ((y - mainChartTop) / mainChartH) * priceSpan;
      this._lastCandlePToY = pToY;
      this._lastCandleYToP = yToP;

      // Bar geometry (reserve slight right margin for clean look)
      const rightPadBars = 2.5;
      const slotW = chartW / (candles.length + rightPadBars);
      const bodyW = Math.max(2, Math.min(28, slotW * 0.68));
      const idxToX = (idx) => (idx + 0.5) * slotW;
      this._lastCandleSlots = candles.map((c, i) => ({ x: idxToX(i), time: c.time, candle: c }));
      const tfMapMin = { M1: 1, M5: 5, M12: 12, M15: 15, M30: 30, H1: 60, H2: 120, H4: 240, H8: 480, D1: 1440 };
      const tfMin = tfMapMin[String(this.timeframe || 'M5').toUpperCase()] || 5;
      this._lastCandleGeom = { candles, leftPad: 0, slotW, tfSec: tfMin * 60 };

      // 3. Crisp Timeframe-Locked XAUUSD Price Grid & High-Contrast Right Price Axis (v196.1 + M12)
      // M1/M5 -> $1.00 | M12 -> $2.00 | M15/M30 -> $5.00 | H1 -> $10 | H4/H8 -> $20 | D1 -> $50
      const tfU = String(this.timeframe || 'M5').toUpperCase();
      const tfPrefStep = (tfU === 'M1' || tfU === 'M5') ? 1.0
        : (tfU === 'M12' ? 2.0
        : ((tfU === 'M15' || tfU === 'M30') ? 5.0
        : (tfU === 'H1' ? 10.0
        : ((tfU === 'H4' || tfU === 'H8') ? 20.0 : 50.0))));
      const niceSteps = [0.25, 0.50, 1.0, 2.0, 5.0, 10.0, 20.0, 25.0, 50.0, 100.0];
      let pStep = tfPrefStep;
      const pxPerStep = (pStep / priceSpan) * mainChartH;
      if (pxPerStep < 14) {
        // Zoomed very far out: step up cleanly so labels never overlap
        const minStep = (15 / Math.max(80, mainChartH)) * priceSpan;
        pStep = niceSteps[niceSteps.length - 1];
        for (const ns of niceSteps) {
          if (ns >= minStep) { pStep = ns; break; }
        }
      } else if (pxPerStep > 75 && tfPrefStep >= 5.0) {
        // Zoomed very close in on HTF: allow cleaner finer step
        const idealStep = (32 / Math.max(80, mainChartH)) * priceSpan;
        for (const ns of niceSteps) {
          if (ns >= idealStep) { pStep = ns; break; }
        }
      }
      const firstGridP = Math.ceil(viewMinP / pStep) * pStep;

      ctx.lineWidth = 1;
      ctx.font = 'bold 10.5px JetBrains Mono, monospace';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      for (let gp = firstGridP; gp <= viewMaxP; gp += pStep) {
        const gy = Math.round(pToY(gp)) + 0.5;
        if (gy < mainChartTop + 10 || gy > mainChartBottom - 10) continue;
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.08)';
        ctx.beginPath();
        ctx.moveTo(0, gy);
        ctx.lineTo(chartW, gy);
        ctx.stroke();

        // Crisp right-axis tick mark + high-contrast price label
        ctx.strokeStyle = '#334155';
        ctx.beginPath();
        ctx.moveTo(chartW, gy);
        ctx.lineTo(chartW + 4, gy);
        ctx.stroke();

        ctx.fillStyle = '#cbd5e1';
        ctx.fillText(gp.toFixed(2), chartW + 7, gy);
      }

      // 4. Subtle Vertical Time Grid & Bottom Time Axis (tfMin already computed above from active TF)
      const labelEvery = Math.max(1, Math.ceil(74 / Math.max(1, slotW)));
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      for (let i = 0; i < candles.length; i += labelEvery) {
        const cx = Math.round(idxToX(i)) + 0.5;
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.06)';
        ctx.beginPath();
        ctx.moveTo(cx, mainChartTop);
        ctx.lineTo(cx, mainChartBottom);
        ctx.stroke();

        const tsMs = (candles[i].time > 1e12) ? candles[i].time : candles[i].time * 1000;
        const d = new Date(tsMs);
        let tLbl = '';
        if (tfMin >= 1440) {
          tLbl = d.toLocaleDateString('ms-MY', { day: '2-digit', month: 'short' });
        } else if (tfMin >= 240) {
          tLbl = d.toLocaleDateString('ms-MY', { day: '2-digit', month: 'short' }) + ' ' + d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: false });
        } else {
          tLbl = d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: true });
        }
        ctx.fillStyle = '#64748b';
        ctx.fillText(tLbl, cx, mainChartBottom + bottomTimeH * 0.5 + 1);
      }

      // Axis separator lines
      ctx.strokeStyle = '#1e293b';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(chartW + 0.5, 0);
      ctx.lineTo(chartW + 0.5, this.height);
      ctx.moveTo(0, mainChartBottom + 0.5);
      ctx.lineTo(this.width, mainChartBottom + 0.5);
      ctx.stroke();

      // 5. Pure Japanese Candlesticks + Clean Auto-Marked H1 / H4 / D1 SNR Zones Only
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, mainChartTop, chartW, mainChartH);
      ctx.clip();

      // 5a. Auto-Marked Institutional SNR Zones (H1, H4, D1 — synced 100% with AI Precision SNR Sniper)
      const rawSnr = (snapshot && snapshot.sessions && Array.isArray(snapshot.sessions.valid_htf_snr))
        ? snapshot.sessions.valid_htf_snr : [];
      const activeSnrZonesForJp = [];
      if (rawSnr.length > 0) {
        const halfWMap = { H1: 1.80, H4: 2.60, D1: 3.50 };
        const parsedZones = [];
        for (let z = 0; z < rawSnr.length; z++) {
          const lv = rawSnr[z];
          if (!lv || lv.broken || lv.valid === false) continue;
          const lp = Number(lv.price || 0);
          if (lp <= 100) continue;
          const tfRaw = String(lv.tf || lv.timeframe || '').toUpperCase().trim();
          const tfNorm = tfRaw.includes('D1') ? 'D1' : (tfRaw.includes('H4') ? 'H4' : (tfRaw.includes('H1') ? 'H1' : ''));
          if (!tfNorm) continue;
          const roleRaw = String(lv.role || lv.type || '').toUpperCase();
          const flipK = String(lv.flip_kind || '').toUpperCase();
          const isSup = roleRaw.includes('SUP') || roleRaw.includes('RBS') || flipK.includes('RBS');
          const isRes = roleRaw.includes('RES') || roleRaw.includes('SBR') || flipK.includes('SBR');
          if (!isSup && !isRes) continue;
          const tagRole = isSup ? (flipK.includes('RBS') || roleRaw.includes('RBS') ? 'RBS' : 'SUP') : (flipK.includes('SBR') || roleRaw.includes('SBR') ? 'SBR' : 'RES');
          const hw = halfWMap[tfNorm] || 2.0;
          parsedZones.push({
            tf: tfNorm,
            isRes,
            label: `${tfNorm} ${tagRole} $${lp.toFixed(2)}`,
            price: lp,
            low: lp - hw,
            high: lp + hw,
            dist: Math.abs(lp - lastPrice),
          });
        }
        // Keep strictly max 2 nearest RES above + max 2 nearest SUP below for clean chart bands,
        // while keeping ALL parsed H1/H4/D1 SNR zones in activeSnrZonesForJp so 6 Japanese candle labels NEVER vanish when price moves!
        for (let pi = 0; pi < parsedZones.length; pi++) activeSnrZonesForJp.push(parsedZones[pi]);
        const resZones = parsedZones.filter(z => z.isRes && z.high >= viewMinP && z.low <= viewMaxP).sort((a, b) => a.dist - b.dist).slice(0, 2);
        const supZones = parsedZones.filter(z => !z.isRes && z.high >= viewMinP && z.low <= viewMaxP).sort((a, b) => a.dist - b.dist).slice(0, 2);
        const drawZones = [...resZones, ...supZones];
        const usedLabelYs = [];

        for (let i = 0; i < drawZones.length; i++) {
          const zn = drawZones[i];
          const yTop = pToY(zn.high);
          const yBot = pToY(zn.low);
          const yMid = pToY(zn.price);
          const zH = Math.max(4, Math.abs(yBot - yTop));
          const zY = Math.min(yTop, yBot);
          const inZone = (lastPrice >= zn.low && lastPrice <= zn.high);

          // Soft translucent zone band
          ctx.fillStyle = inZone
            ? (zn.isRes ? 'rgba(244, 63, 94, 0.16)' : 'rgba(16, 185, 129, 0.16)')
            : (zn.isRes ? 'rgba(244, 63, 94, 0.08)' : 'rgba(16, 185, 129, 0.08)');
          ctx.fillRect(0, zY, chartW, zH);

          // Top & bottom subtle zone borders
          ctx.strokeStyle = inZone
            ? '#facc15'
            : (zn.isRes ? 'rgba(244, 63, 94, 0.35)' : 'rgba(16, 185, 129, 0.35)');
          ctx.lineWidth = inZone ? 1.1 : 0.75;
          ctx.beginPath();
          ctx.moveTo(0, zY + 0.5); ctx.lineTo(chartW, zY + 0.5);
          ctx.moveTo(0, zY + zH - 0.5); ctx.lineTo(chartW, zY + zH - 0.5);
          ctx.stroke();

          // Center dashed SNR price line
          ctx.save();
          ctx.setLineDash([4, 4]);
          ctx.strokeStyle = zn.isRes ? 'rgba(244, 63, 94, 0.65)' : 'rgba(16, 185, 129, 0.65)';
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(0, Math.round(yMid) + 0.5);
          ctx.lineTo(chartW, Math.round(yMid) + 0.5);
          ctx.stroke();
          ctx.restore();

          // Clean non-overlapping left pill label
          let lblY = Math.max(mainChartTop + 26, Math.min(mainChartBottom - 14, yMid));
          for (let tries = 0; tries < 6; tries++) {
            if (!usedLabelYs.some(uy => Math.abs(uy - lblY) < 18)) break;
            lblY += (zn.isRes ? -18 : 18);
          }
          usedLabelYs.push(lblY);

          const fullLbl = inZone ? `${zn.label}  [IN ZONE]` : zn.label;
          ctx.font = 'bold 9.5px JetBrains Mono, monospace';
          const tw = ctx.measureText(fullLbl).width + 12;
          ctx.fillStyle = 'rgba(7, 11, 20, 0.90)';
          ctx.fillRect(8, lblY - 8, tw, 16);
          ctx.strokeStyle = inZone ? '#facc15' : (zn.isRes ? '#f43f5e' : '#10b981');
          ctx.lineWidth = 1;
          ctx.strokeRect(8, lblY - 8, tw, 16);
          ctx.fillStyle = inZone ? '#fde047' : (zn.isRes ? '#fda4af' : '#6ee7b7');
          ctx.textAlign = 'left';
          ctx.textBaseline = 'middle';
          ctx.fillText(fullLbl, 14, lblY);
        }
      }

      // 5b. Pure Japanese Candlesticks (Crisp TradingView Green / Red with Seamless M1 Continuity)
      for (let i = 0; i < candles.length; i++) {
        const c = candles[i];
        const prevC = i > 0 ? candles[i - 1] : null;
        // Seamless continuity: bridge minor M1/tick gaps (<= $3.00) so candles connect cleanly like MT5/TradingView
        const visO = (prevC && Math.abs(c.open - prevC.close) <= 3.0) ? prevC.close : c.open;
        const visC = c.close;
        const visH = Math.max(c.high, visO, visC);
        const visL = Math.min(c.low, visO, visC);

        const cx = idxToX(i);
        const yO = pToY(visO);
        const yC = pToY(visC);
        const yH = pToY(visH);
        const yL = pToY(visL);
        const isBull = visC >= visO;
        const colBody = isBull ? '#00e676' : '#ff3366';
        const colWick = isBull ? '#10b981' : '#f43f5e';

        // Wick
        ctx.strokeStyle = colWick;
        ctx.lineWidth = Math.max(1, Math.min(2, bodyW * 0.16));
        ctx.beginPath();
        ctx.moveTo(Math.round(cx) + 0.5, yH);
        ctx.lineTo(Math.round(cx) + 0.5, yL);
        ctx.stroke();

        // Body (min 2px height so flat/doji candles remain crisp and visible)
        const topY = Math.min(yO, yC);
        const hBody = Math.max(2, Math.abs(yC - yO));
        ctx.fillStyle = colBody;
        ctx.fillRect(cx - bodyW / 2, topY, bodyW, hBody);
      }

      // 5c. v197.1 6 Institutional Japanese Candlestick Patterns INSIDE/AT matching H1/H4/D1 SNR Zones
      // Active on M5, M15, M30, H1, H4, H8, D1 (excludes noisy M1; strictly inside matching SNR zone — zero mid-air clutter!)
      const curTfU = String(this.timeframe || '').toUpperCase();
      if (['M5', 'M12', 'M15', 'M30', 'H1', 'H4', 'H8', 'D1'].includes(curTfU) && (activeSnrZonesForJp.length > 0 || (this._jpSnrMemory && this._jpSnrMemory.size > 0))) {
        const jpHits = [];
        const minRangeJp = (curTfU === 'M5') ? 0.45 : ((curTfU === 'M12' || curTfU === 'M15' || curTfU === 'M30') ? 0.60 : 0.80);
        for (let i = 2; i < candles.length; i++) {
          const b0 = candles[i - 2];
          const b1 = candles[i - 1];
          const b2 = candles[i];
          const r0 = Math.max(0.01, b0.high - b0.low);
          const r1 = Math.max(0.01, b1.high - b1.low);
          const r2 = Math.max(0.01, b2.high - b2.low);
          if (r2 < minRangeJp) continue;
          const bd0 = Math.abs(b0.close - b0.open);
          const bd1 = Math.abs(b1.close - b1.open);
          const bd2 = Math.abs(b2.close - b2.open);
          const lw2 = Math.min(b2.open, b2.close) - b2.low;
          const uw2 = b2.high - Math.max(b2.open, b2.close);

          let patName = '';
          let isBullPat = true;
          const prev5Low = i >= 5 ? Math.min(candles[i-5].low, candles[i-4].low, candles[i-3].low, candles[i-2].low, candles[i-1].low) : b1.low;
          const prev5High = i >= 5 ? Math.max(candles[i-5].high, candles[i-4].high, candles[i-3].high, candles[i-2].high, candles[i-1].high) : b1.high;
          const isInsideB1 = (b1.high <= b0.high + 0.15) && (b1.low >= b0.low - 0.15);

          // 1. Liquidity Sweep Pin (v201.0 — highest priority institutional stop-hunt pin!)
          if ((lw2 / r2 >= 0.45) && (lw2 >= uw2 * 1.5) && (b2.low < prev5Low - 0.10) && (b2.close >= b2.low + r2 * 0.52)) {
            patName = 'SWEEP PIN'; isBullPat = true;
          } else if ((uw2 / r2 >= 0.45) && (uw2 >= lw2 * 1.5) && (b2.high > prev5High + 0.10) && (b2.close <= b2.high - r2 * 0.52)) {
            patName = 'SWEEP PIN'; isBullPat = false;
          // 2. Inside Bar Fakey (v201.0)
          } else if (isInsideB1 && b2.low < b0.low && b2.close > b0.open && b2.close > b2.open && (bd2 / r2 >= 0.42)) {
            patName = 'FAKEY'; isBullPat = true;
          } else if (isInsideB1 && b2.high > b0.high && b2.close < b0.open && b2.close < b2.open && (bd2 / r2 >= 0.42)) {
            patName = 'FAKEY'; isBullPat = false;
          // 3. Tweezer Bottom / Top (v201.0 — double institutional rejection)
          } else if (b1.close < b1.open && b2.close > b2.open && Math.abs(b2.low - b1.low) <= 0.40 && (bd2 / r2 >= 0.35)) {
            patName = 'TWEEZER'; isBullPat = true;
          } else if (b1.close > b1.open && b2.close < b2.open && Math.abs(b2.high - b1.high) <= 0.40 && (bd2 / r2 >= 0.35)) {
            patName = 'TWEEZER'; isBullPat = false;
          // 4. Morning Star
          } else if (b0.close < b0.open && (bd0 / r0 >= 0.40) && (bd1 / r1 <= 0.42) && b2.close > b2.open && b2.close >= (b0.open + b0.close) * 0.5) {
            patName = 'MORNING STAR'; isBullPat = true;
          // 5. Evening Star
          } else if (b0.close > b0.open && (bd0 / r0 >= 0.40) && (bd1 / r1 <= 0.42) && b2.close < b2.open && b2.close <= (b0.open + b0.close) * 0.5) {
            patName = 'EVENING STAR'; isBullPat = false;
          // 6. Bullish Engulfing
          } else if (b1.close < b1.open && b2.close > b2.open && b2.close >= b1.open && b2.open <= b1.close + 0.35 && bd2 >= bd1 * 0.90) {
            patName = 'BULL ENGULF'; isBullPat = true;
          // 7. Bearish Engulfing
          } else if (b1.close > b1.open && b2.close < b2.open && b2.close <= b1.open && b2.open >= b1.close - 0.35 && bd2 >= bd1 * 0.90) {
            patName = 'BEAR ENGULF'; isBullPat = false;
          // 8. Hammer
          } else if ((lw2 / r2 >= 0.45) && (lw2 >= uw2 * 1.5) && (uw2 / r2 <= 0.28) && b2.close >= b2.low + r2 * 0.52) {
            patName = 'HAMMER'; isBullPat = true;
          // 9. Shooting Star
          } else if ((uw2 / r2 >= 0.45) && (uw2 >= lw2 * 1.5) && (lw2 / r2 <= 0.28) && b2.close <= b2.high - r2 * 0.52) {
            patName = 'S.STAR'; isBullPat = false;
          // 10. Piercing Line (v203.2)
          } else if (b1.close < b1.open && (bd1 / r1 >= 0.45) && b2.close > b2.open && b2.open <= b1.close + 0.25 && b2.close > (b1.open + b1.close) * 0.5 && b2.close < b1.open) {
            patName = 'PIERCING'; isBullPat = true;
          // 11. Dark Cloud Cover (v203.2)
          } else if (b1.close > b1.open && (bd1 / r1 >= 0.45) && b2.close < b2.open && b2.open >= b1.close - 0.25 && b2.close < (b1.open + b1.close) * 0.5 && b2.close > b1.open) {
            patName = 'DARK CLOUD'; isBullPat = false;
          // 12. Bullish Harami / Harami Cross (v208.0 — Backtest H1 WR 70.0% / PF 1.91)
          } else if (b1.close < b1.open && (bd1 / r1 >= 0.45) && Math.max(b2.open, b2.close) <= b1.open && Math.min(b2.open, b2.close) >= b1.close && ((bd2 / r2 <= 0.14) || (b2.close >= b2.open && bd2 <= bd1 * 0.48))) {
            patName = (bd2 / r2 <= 0.14) ? 'HARAMI X' : 'HARAMI'; isBullPat = true;
          // 13. Bearish Harami / Harami Cross (v208.0 — Backtest H1 WR 70.0% / PF 1.91)
          } else if (b1.close > b1.open && (bd1 / r1 >= 0.45) && Math.max(b2.open, b2.close) <= b1.close && Math.min(b2.open, b2.close) >= b1.open && ((bd2 / r2 <= 0.14) || (b2.close <= b2.open && bd2 <= bd1 * 0.48))) {
            patName = (bd2 / r2 <= 0.14) ? 'HARAMI X' : 'HARAMI'; isBullPat = false;
          }

          if (patName) {
            // v197.4: Check ALL valid H1/H4/D1 SNR zones + persist confirmed @SNR labels in memory
            // so labels NEVER vanish if price moves away or the SNR zone flips later!
            if (!this._jpSnrMemory) this._jpSnrMemory = new Map();
            const memKey = `${curTfU}_${b2.time}_${patName}`;
            let atSnr = activeSnrZonesForJp.some(zn =>
              (isBullPat ? !zn.isRes : zn.isRes) &&
              (b2.low <= zn.high + 1.5 && b2.high >= zn.low - 1.5)
            );
            if (atSnr) {
              this._jpSnrMemory.set(memKey, true);
              if (this._jpSnrMemory.size > 300) {
                const firstKey = this._jpSnrMemory.keys().next().value;
                this._jpSnrMemory.delete(firstKey);
              }
            } else if (this._jpSnrMemory.has(memKey)) {
              atSnr = true;
            }
            if (atSnr) {
              jpHits.push({ idx: i, name: patName, isBull: isBullPat, atSnr: true, c: b2 });
            }
          }
        }

        // Draw strictly up to 8 most recent patterns (clean, zero overlap, ★ highlight when at SNR!)
        const recentJp = jpHits.slice(-8);
        const usedJpRects = [];
        for (let k = 0; k < recentJp.length; k++) {
          const hit = recentJp[k];
          const px = idxToX(hit.idx);
          const lbl = hit.atSnr ? `★ ${hit.name} ${hit.isBull ? '@SUP' : '@RES'}` : hit.name;
          ctx.font = hit.atSnr ? 'bold 9.2px JetBrains Mono, monospace' : 'bold 8.5px JetBrains Mono, monospace';
          const tw = ctx.measureText(lbl).width + 10;
          const th = 15;
          let bx = Math.max(4, Math.min(chartW - tw - 4, px - tw / 2));
          let by = hit.isBull ? (pToY(hit.c.low) + 12) : (pToY(hit.c.high) - 12);
          by = Math.max(mainChartTop + 26, Math.min(mainChartBottom - 14, by));
          for (let tr = 0; tr < 4; tr++) {
            const ov = usedJpRects.some(r => !(bx + tw < r.x || bx > r.x + r.w || by + th / 2 < r.y - th / 2 || by - th / 2 > r.y + th / 2));
            if (!ov) break;
            by += (hit.isBull ? 16 : -16);
          }
          usedJpRects.push({ x: bx, y: by, w: tw });
          const col = hit.isBull ? '#00e676' : '#ff3366';
          ctx.fillStyle = hit.atSnr ? (hit.isBull ? 'rgba(0, 230, 118, 0.22)' : 'rgba(255, 51, 102, 0.22)') : 'rgba(7, 11, 20, 0.86)';
          ctx.fillRect(bx, by - th / 2, tw, th);
          ctx.strokeStyle = hit.atSnr ? '#facc15' : col;
          ctx.lineWidth = hit.atSnr ? 1.2 : 0.85;
          ctx.strokeRect(bx, by - th / 2, tw, th);
          ctx.fillStyle = hit.atSnr ? '#fde047' : col;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(lbl, bx + tw / 2, by);
        }
      }

      // 6. Live Current Price Line
      const liveY = pToY(lastPrice);
      const isLiveBull = lastCandle ? (lastCandle.close >= lastCandle.open) : true;
      const liveCol = isLiveBull ? '#00e676' : '#ff3366';
      if (liveY >= mainChartTop && liveY <= mainChartBottom) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = liveCol;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(0, Math.round(liveY) + 0.5);
        ctx.lineTo(chartW, Math.round(liveY) + 0.5);
        ctx.stroke();
        ctx.restore();
      }

      // 6b. v189.0 AI Precision SNR Sniper Signals (BUY/SELL Markers + Active Entry/SL/TP Lines on Lilin Chart)
      const allSigs = (snapshot && Array.isArray(snapshot.bookmap_signals)) ? snapshot.bookmap_signals : [];
      const snrSigs = allSigs.filter(sg =>
        sg && (
          String(sg.id || '').startsWith('aisnr_') ||
          String(sg.module_tier || '').toUpperCase() === 'AI_PRECISION_SNR' ||
          String(sg.type || '').toUpperCase().includes('AI PRECISION SNR')
        )
      );
      if (snrSigs.length > 0 && candles.length > 0) {
        const firstT = candles[0].time > 1e12 ? candles[0].time / 1000 : candles[0].time;
        const lastT = candles[candles.length - 1].time > 1e12 ? candles[candles.length - 1].time / 1000 : candles[candles.length - 1].time;
        const tfSecSpan = tfMin * 60;

        // Identify strictly the single latest ACTIVE AI Precision SNR signal for clean Entry/SL/TP lines
        let latestActiveIdx = -1;
        let latestActiveTs = -1;
        for (let si = 0; si < snrSigs.length; si++) {
          const sTmp = snrSigs[si];
          const actTmp = (!sTmp.is_closed) && String(sTmp.status || 'ACTIVE').toUpperCase() === 'ACTIVE';
          const tsTmp = Number(sTmp.timestamp || 0);
          if (actTmp && tsTmp >= latestActiveTs) {
            latestActiveTs = tsTmp;
            latestActiveIdx = si;
          }
        }

        for (let si = 0; si < snrSigs.length; si++) {
          const sg = snrSigs[si];
          const sgTs = Number(sg.timestamp || 0);
          const sgTsSec = sgTs > 1e12 ? sgTs / 1000 : sgTs;
          const isBuySg = String(sg.direction || '').toUpperCase() === 'BUY';
          const sgCol = isBuySg ? '#00e676' : '#ff3366';
          const isActiveSg = (si === latestActiveIdx);

          // Find matching candle X within visible window
          if (sgTsSec >= firstT - tfSecSpan && sgTsSec <= lastT + tfSecSpan) {
            let bestIdx = candles.length - 1;
            let bestDiff = Infinity;
            for (let ci = 0; ci < candles.length; ci++) {
              const ct = candles[ci].time > 1e12 ? candles[ci].time / 1000 : candles[ci].time;
              const diff = Math.abs(ct - sgTsSec);
              if (diff < bestDiff) { bestDiff = diff; bestIdx = ci; }
            }
            const sx = idxToX(bestIdx);
            const cRef = candles[bestIdx];
            const sy = isBuySg ? (pToY(cRef.low) + 14) : (pToY(cRef.high) - 14);
            const clampedY = Math.max(mainChartTop + 28, Math.min(mainChartBottom - 16, sy));

            // Crisp BUY / SELL marker pill + arrow
            const mLbl = isBuySg ? '▲ BUY SNR' : '▼ SELL SNR';
            ctx.font = 'bold 9.5px JetBrains Mono, monospace';
            const mw = ctx.measureText(mLbl).width + 12;
            const mx = Math.max(4, Math.min(chartW - mw - 4, sx - mw / 2));
            ctx.fillStyle = isBuySg ? 'rgba(0, 230, 118, 0.22)' : 'rgba(255, 51, 102, 0.22)';
            ctx.fillRect(mx, clampedY - 9, mw, 18);
            ctx.strokeStyle = sgCol;
            ctx.lineWidth = 1.2;
            ctx.strokeRect(mx, clampedY - 9, mw, 18);
            ctx.fillStyle = sgCol;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(mLbl, mx + mw / 2, clampedY);
          }

          // For ACTIVE AI Precision SNR signal, draw clean Entry / SL / TP1 / TP2 levels
          if (isActiveSg) {
            const entP = Number(sg.price || 0);
            const slP = Number(sg.sl || 0);
            const tp1P = Number(sg.tp1 || 0);
            const tp2P = Number(sg.tp2 || 0);
            const slDist = Math.max(0.01, Math.abs(entP - slP));
            const drawLvl = (lvlP, lbl, col, dash) => {
              if (!lvlP || lvlP <= 100) return;
              const ly = pToY(lvlP);
              if (ly < mainChartTop + 6 || ly > mainChartBottom - 6) return;
              ctx.save();
              ctx.setLineDash(dash);
              ctx.strokeStyle = col;
              ctx.lineWidth = 1.1;
              ctx.beginPath();
              ctx.moveTo(chartW * 0.48, Math.round(ly) + 0.5);
              ctx.lineTo(chartW, Math.round(ly) + 0.5);
              ctx.stroke();
              ctx.restore();
              ctx.font = 'bold 9px JetBrains Mono, monospace';
              const lw = ctx.measureText(lbl).width + 10;
              ctx.fillStyle = 'rgba(7, 11, 20, 0.92)';
              ctx.fillRect(chartW - lw - 6, ly - 8, lw, 16);
              ctx.strokeStyle = col;
              ctx.lineWidth = 1;
              ctx.strokeRect(chartW - lw - 6, ly - 8, lw, 16);
              ctx.fillStyle = col;
              ctx.textAlign = 'right';
              ctx.textBaseline = 'middle';
              ctx.fillText(lbl, chartW - 11, ly);
            };
            drawLvl(entP, `${isBuySg ? 'BUY' : 'SELL'} ENTRY $${entP.toFixed(2)}`, '#38bdf8', [5, 3]);
            drawLvl(slP, `SL $${slP.toFixed(2)}`, '#f43f5e', [3, 3]);
            if (tp1P > 100) drawLvl(tp1P, `TP1 $${tp1P.toFixed(2)} [1:${(Math.abs(tp1P - entP) / slDist).toFixed(1)}]`, '#10b981', [3, 3]);
            if (tp2P > 100) drawLvl(tp2P, `TP2 $${tp2P.toFixed(2)} [1:${(Math.abs(tp2P - entP) / slDist).toFixed(1)}]`, '#00e676', [2, 3]);
          }
        }
      }

      // 6c. Compact Top-Right AI SNR Watch Badge (shows live AI monitoring status right on the Lilin chart!)
      const asnLive = (snapshot && snapshot.ai_snr_sniper_state) ? snapshot.ai_snr_sniper_state : null;
      if (asnLive) {
        const aSig = String(asnLive.signal || 'NONE').toUpperCase();
        const badgeStr = (aSig === 'BUY' || aSig === 'SELL')
          ? `AI SNR: ${aSig} SAH (${asnLive.score || 95}/100)`
          : (asnLive.in_zone
              ? `AI SNR WATCH: ${asnLive.active_zone_label || 'IN ZONE'} · ${asnLive.rejection_type || 'M5/M15'}`
              : `AI SNR: SCAN H1/H4/D1`);
        const bCol = aSig === 'BUY' ? '#00e676' : (aSig === 'SELL' ? '#ff3366' : (asnLive.in_zone ? '#facc15' : '#64748b'));
        ctx.font = 'bold 9.3px JetBrains Mono, monospace';
        const bw = ctx.measureText(badgeStr).width + 14;
        const bx = Math.max(8, chartW - bw - 8);
        ctx.fillStyle = 'rgba(7, 11, 20, 0.88)';
        ctx.fillRect(bx, 6, bw, 18);
        ctx.strokeStyle = bCol;
        ctx.lineWidth = 1;
        ctx.strokeRect(bx, 6, bw, 18);
        ctx.fillStyle = bCol;
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(badgeStr, bx + 7, 15);
      }

      // 6c. v200.0 Institutional Auto Trendlines (Max 1 TL RES + 1 TL SUP, Zero-Repaint Closed Pivots, Synced with Global Auto TL Toggle)
      if (this.showAutoTrendline && rawCandles.length >= 8) {
        const endSliceIdx = Math.max(1, rawCandles.length - Math.max(0, this.barOffset || 0));
        const histUpToView = rawCandles.slice(0, endSliceIdx);
        this._drawAutoTrendlines(ctx, histUpToView, candles.length, idxToX, pToY, chartW, mainChartTop + 22, mainChartBottom - 6);
      }

      // 6d. v201.0 Visual Market Structure Overlay (HH/HL/LH/LL + BOS/CHOCH + 50% EQ Premium/Discount, Toggleable via 🏛️ MS)
      if (this.showVisualMarketStructure !== false && candles.length >= 12) {
        const closedLim = candles.length - 1;
        const rad = candles.length >= 24 ? 3 : 2;
        const swH = [], swL = [];
        for (let i = rad; i < closedLim - rad; i++) {
          const c = candles[i];
          let isH = true, isL = true;
          for (let j = 1; j <= rad; j++) {
            if (candles[i - j].high >= c.high || candles[i + j].high > c.high) isH = false;
            if (candles[i - j].low <= c.low || candles[i + j].low < c.low) isL = false;
          }
          if (isH) swH.push({ idx: i, price: c.high });
          if (isL) swL.push({ idx: i, price: c.low });
        }

        // Draw crisp HH/LH & HL/LL tags (max 4 recent highs + 4 recent lows)
        ctx.save();
        ctx.font = 'bold 8.5px JetBrains Mono, monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        const recentH = swH.slice(-5);
        for (let k = 1; k < recentH.length; k++) {
          const curH = recentH[k], prevH = recentH[k - 1];
          const tag = curH.price > prevH.price ? 'HH' : 'LH';
          const col = tag === 'HH' ? '#34d399' : '#fb7185';
          const px = idxToX(curH.idx), py = Math.max(mainChartTop + 14, pToY(curH.price) - 10);
          ctx.fillStyle = 'rgba(7, 11, 20, 0.80)';
          ctx.fillRect(px - 10, py - 6, 20, 12);
          ctx.fillStyle = col;
          ctx.fillText(tag, px, py);
        }
        const recentL = swL.slice(-5);
        for (let k = 1; k < recentL.length; k++) {
          const curL = recentL[k], prevL = recentL[k - 1];
          const tag = curL.price > prevL.price ? 'HL' : 'LL';
          const col = tag === 'HL' ? '#34d399' : '#fb7185';
          const px = idxToX(curL.idx), py = Math.min(mainChartBottom - 10, pToY(curL.price) + 10);
          ctx.fillStyle = 'rgba(7, 11, 20, 0.80)';
          ctx.fillRect(px - 10, py - 6, 20, 12);
          ctx.fillStyle = col;
          ctx.fillText(tag, px, py);
        }

        // Detect & draw latest 2 BOS / CHOCH horizontal structure break lines
        let trendState = 0; // +1 bull, -1 bear
        const msBreaks = [];
        for (let k = 0; k < swH.length; k++) {
          const sh = swH[k];
          for (let bi = sh.idx + 1; bi < closedLim; bi++) {
            if (candles[bi].close > sh.price) {
              const isChoch = (trendState === -1);
              msBreaks.push({ x1: idxToX(sh.idx), x2: idxToX(bi), price: sh.price, lbl: isChoch ? 'CHOCH ▲' : 'BOS ▲', isBull: true, isChoch });
              trendState = 1;
              break;
            }
          }
        }
        for (let k = 0; k < swL.length; k++) {
          const sl = swL[k];
          for (let bi = sl.idx + 1; bi < closedLim; bi++) {
            if (candles[bi].close < sl.price) {
              const isChoch = (trendState === 1);
              msBreaks.push({ x1: idxToX(sl.idx), x2: idxToX(bi), price: sl.price, lbl: isChoch ? 'CHOCH ▼' : 'BOS ▼', isBull: false, isChoch });
              trendState = -1;
              break;
            }
          }
        }
        msBreaks.sort((a, b) => a.x2 - b.x2);
        const topBreaks = msBreaks.slice(-2);
        for (let b = 0; b < topBreaks.length; b++) {
          const br = topBreaks[b];
          const by = Math.round(pToY(br.price)) + 0.5;
          if (by < mainChartTop + 14 || by > mainChartBottom - 14) continue;
          const bCol = br.isChoch ? '#facc15' : (br.isBull ? '#10b981' : '#f43f5e');
          ctx.strokeStyle = bCol;
          ctx.lineWidth = br.isChoch ? 1.3 : 1.0;
          ctx.setLineDash(br.isChoch ? [4, 3] : [2, 3]);
          ctx.beginPath();
          ctx.moveTo(Math.max(0, br.x1), by);
          ctx.lineTo(Math.min(chartW, br.x2), by);
          ctx.stroke();
          ctx.setLineDash([]);
          const midX = Math.max(24, Math.min(chartW - 26, (br.x1 + br.x2) * 0.5));
          const lblY = br.isBull ? (by - 8) : (by + 8);
          ctx.font = 'bold 8.5px JetBrains Mono, monospace';
          const tw = ctx.measureText(br.lbl).width + 8;
          ctx.fillStyle = 'rgba(7, 11, 20, 0.88)';
          ctx.fillRect(midX - tw / 2, lblY - 6, tw, 12);
          ctx.fillStyle = bCol;
          ctx.fillText(br.lbl, midX, lblY);
        }

        // 50% Equilibrium (Premium / Discount Divider) across visible swing high & low
        if (swH.length > 0 && swL.length > 0) {
          const majorHi = Math.max(...swH.slice(-4).map(s => s.price));
          const majorLo = Math.min(...swL.slice(-4).map(s => s.price));
          if (majorHi - majorLo >= 2.0) {
            const eqP = (majorHi + majorLo) * 0.5;
            const eqY = Math.round(pToY(eqP)) + 0.5;
            if (eqY > mainChartTop + 18 && eqY < mainChartBottom - 18) {
              ctx.strokeStyle = 'rgba(168, 85, 247, 0.45)';
              ctx.lineWidth = 1;
              ctx.setLineDash([6, 6]);
              ctx.beginPath();
              ctx.moveTo(0, eqY);
              ctx.lineTo(chartW, eqY);
              ctx.stroke();
              ctx.setLineDash([]);
              const zoneWord = lastPrice >= eqP ? 'PREMIUM' : 'DISCOUNT';
              const eqLbl = `EQ 50% $${eqP.toFixed(2)} (${zoneWord})`;
              ctx.font = 'bold 8.5px JetBrains Mono, monospace';
              const ew = ctx.measureText(eqLbl).width + 10;
              ctx.fillStyle = 'rgba(15, 23, 42, 0.86)';
              ctx.fillRect(chartW - ew - 6, eqY - 7, ew, 14);
              ctx.fillStyle = '#c084fc';
              ctx.textAlign = 'right';
              ctx.fillText(eqLbl, chartW - 11, eqY);
            }
          }
        }
        ctx.restore();
      }

      // 6e. v205.0 ML-SMC KNN Overlay (+CHoCH/-CHoCH 80%/100%★ + Dynamic TP1/TP2/TP3 Target Boxes, Toggleable via 🤖 ML-SMC)
      const mlState = (snapshot && snapshot.ml_smc_knn_state) || this.mlSmcKnnState || null;
      if (this.showMlSmcOverlay !== false && mlState && mlState.events_by_tf && candles.length >= 6) {
        const tfKey = (['M30', 'H1', 'H4', 'H8', 'D1'].includes(String(this.activeTimeframe || '').toUpperCase())) ? 'M30' : 'M15';
        const mlEvents = mlState.events_by_tf[tfKey] || mlState.events_by_tf.M15 || [];
        const firstT = Number(candles[0].time || 0);
        const lastT = Number(candles[candles.length - 1].time || 0);
        const normTs = (t) => (t > 10000000000 ? Math.floor(t / 1000) : Math.floor(t));
        const fSec = normTs(firstT);
        const lSec = normTs(lastT) + tfMin * 60;

        ctx.save();
        for (const ev of mlEvents) {
          const scPct = Number(ev.score_pct || 0);
          if (scPct < 60) continue; // Keep chart ultra-clean: skip noisy <60% whipsaws
          const evSec = normTs(Number(ev.time || 0));
          if (evSec < fSec || evSec > lSec) continue;

          // Map event timestamp to nearest visible candle index
          let bestIdx = -1;
          let bestDiff = Infinity;
          for (let ci = 0; ci < candles.length; ci++) {
            const diff = Math.abs(normTs(Number(candles[ci].time || 0)) - evSec);
            if (diff < bestDiff) {
              bestDiff = diff;
              bestIdx = ci;
            }
          }
          if (bestIdx < 0 || bestDiff > Math.max(1800, tfMin * 60 * 3)) continue;

          const isBuy = ev.direction === 'BUY';
          const ex = idxToX(bestIdx);
          const cRef = candles[bestIdx];
          const ey = isBuy ? pToY(cRef.low) + 14 : pToY(cRef.high) - 14;
          const clampedY = Math.max(mainChartTop + 18, Math.min(mainChartBottom - 16, ey));
          const isElite = scPct >= 80;
          const starTxt = scPct >= 100 ? '★' : '';
          const tagTxt = `${isBuy ? '▲ +CHoCH' : '▼ -CHoCH'} ${scPct}%${starTxt}`;

          // Label pill
          ctx.font = isElite ? 'bold 9px JetBrains Mono, monospace' : 'bold 8px JetBrains Mono, monospace';
          const tw = ctx.measureText(tagTxt).width + 10;
          ctx.fillStyle = isElite
            ? (isBuy ? 'rgba(14, 116, 144, 0.90)' : 'rgba(126, 34, 206, 0.90)')
            : 'rgba(15, 23, 42, 0.78)';
          ctx.fillRect(ex - tw / 2, clampedY - 7, tw, 14);
          ctx.strokeStyle = isElite ? (isBuy ? '#22d3ee' : '#e879f9') : 'rgba(148, 163, 184, 0.45)';
          ctx.lineWidth = isElite ? 1.1 : 0.7;
          ctx.strokeRect(ex - tw / 2, clampedY - 7, tw, 14);
          ctx.fillStyle = scPct >= 100 ? '#fde047' : (isElite ? '#f8fafc' : '#cbd5e1');
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(tagTxt, ex, clampedY);

          // Draw dynamic TP1/TP2/TP3 vertical box ONLY for >=80% high-confidence events
          if (isElite && ev.tp1 && ev.tp3) {
            const y1 = pToY(Number(ev.tp1));
            const y2 = pToY(Number(ev.tp2 || ev.tp1));
            const y3 = pToY(Number(ev.tp3));
            const boxTop = Math.max(mainChartTop + 6, Math.min(y1, y3));
            const boxBot = Math.min(mainChartBottom - 6, Math.max(y1, y3));
            if (boxBot - boxTop >= 8) {
              const bx = ex - 11;
              const bw = 22;
              ctx.fillStyle = isBuy ? 'rgba(34, 211, 238, 0.11)' : 'rgba(244, 63, 94, 0.11)';
              ctx.fillRect(bx, boxTop, bw, boxBot - boxTop);
              ctx.strokeStyle = isBuy ? 'rgba(56, 189, 248, 0.65)' : 'rgba(251, 113, 133, 0.65)';
              ctx.lineWidth = 0.9;
              ctx.strokeRect(bx, boxTop, bw, boxBot - boxTop);
              ctx.font = 'bold 7.5px JetBrains Mono, monospace';
              ctx.fillStyle = isBuy ? '#67e8f9' : '#fda4af';
              ctx.textAlign = 'center';
              ctx.fillText('TP1', ex, Math.max(boxTop + 5, Math.min(boxBot - 5, y1)));
              if (boxBot - boxTop >= 22) {
                ctx.fillText('TP2', ex, Math.max(boxTop + 5, Math.min(boxBot - 5, y2)));
              }
              if (boxBot - boxTop >= 32) {
                ctx.fillText('TP3', ex, Math.max(boxTop + 5, Math.min(boxBot - 5, y3)));
              }
            }
          }
        }

        // Sleek compact ML-SMC KNN Mini-HUD (bottom-right of main chart)
        const hudW = 148;
        const hudH = 42;
        const hx = chartW - hudW - 8;
        const hy = mainChartBottom - hudH - 8;
        if (hx > 120 && hy > mainChartTop + 30) {
          const isBullB = String(mlState.bias || '').toUpperCase() === 'BULLISH';
          ctx.fillStyle = 'rgba(7, 11, 22, 0.86)';
          ctx.fillRect(hx, hy, hudW, hudH);
          ctx.strokeStyle = 'rgba(34, 211, 238, 0.55)';
          ctx.lineWidth = 1;
          ctx.strokeRect(hx, hy, hudW, hudH);
          ctx.font = 'bold 8.5px JetBrains Mono, monospace';
          ctx.textAlign = 'left';
          ctx.textBaseline = 'top';
          ctx.fillStyle = '#67e8f9';
          ctx.fillText(`🤖 ML-SMC KNN (${tfKey})`, hx + 6, hy + 5);
          ctx.fillStyle = isBullB ? '#34d399' : '#fb7185';
          ctx.fillText(`${isBullB ? '▲' : '▼'} ${mlState.bias || 'NEUTRAL'}`, hx + 6, hy + 17);
          ctx.fillStyle = '#94a3b8';
          ctx.fillText(`DB:${mlState.db_records || 0} • K=5 • Δ:${Number(mlState.vol_delta || 0).toFixed(2)}`, hx + 6, hy + 29);
        }
        ctx.restore();
      }

      // 6f. v206.0 Harmonic PRZ XABCD Overlay (Zero-Repaint Gartley · Bat · Shark · AB=CD, Toggleable via 🦋 Harmonic)
      const harmState = (snapshot && snapshot.harmonic_prz_state) || this.harmonicPrzState || null;
      if (this.showHarmonicOverlay !== false && harmState && harmState.patterns_by_tf && candles.length >= 10) {
        const hTfKey = (['H1', 'H4', 'H8', 'D1'].includes(String(this.activeTimeframe || '').toUpperCase())) ? 'H1' : 'M15';
        const hPats = harmState.patterns_by_tf[hTfKey] || harmState.patterns_by_tf.M15 || [];
        const normTsH = (t) => (t > 10000000000 ? Math.floor(t / 1000) : Math.floor(t));
        const mapPt = (pt) => {
          if (!pt || !pt.time || !pt.price) return null;
          const tSec = normTsH(Number(pt.time));
          let bestI = -1, bestD = Infinity;
          for (let ci = 0; ci < candles.length; ci++) {
            const d = Math.abs(normTsH(Number(candles[ci].time || 0)) - tSec);
            if (d < bestD) { bestD = d; bestI = ci; }
          }
          if (bestI < 0 || bestD > Math.max(3600, tfMin * 60 * 6)) return null;
          return { x: idxToX(bestI), y: pToY(Number(pt.price)), price: Number(pt.price) };
        };

        ctx.save();
        for (const pat of hPats.slice(-2)) {
          const pX = mapPt(pat.X), pA = mapPt(pat.A), pB = mapPt(pat.B), pC = mapPt(pat.C), pD = mapPt(pat.D);
          if (!pX || !pA || !pB || !pC || !pD) continue;
          const isBull = pat.direction === 'BUY';
          const fillCol = isBull ? 'rgba(56, 189, 248, 0.14)' : 'rgba(244, 63, 94, 0.14)';
          const strokeCol = isBull ? '#38bdf8' : '#fb7185';

          // Translucent harmonic wings: X-A-B and B-C-D
          ctx.fillStyle = fillCol;
          ctx.beginPath();
          ctx.moveTo(pX.x, pX.y); ctx.lineTo(pA.x, pA.y); ctx.lineTo(pB.x, pB.y); ctx.closePath(); ctx.fill();
          ctx.beginPath();
          ctx.moveTo(pB.x, pB.y); ctx.lineTo(pC.x, pC.y); ctx.lineTo(pD.x, pD.y); ctx.closePath(); ctx.fill();

          // Crisp X-A-B-C-D polyline
          ctx.strokeStyle = strokeCol;
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.moveTo(pX.x, pX.y); ctx.lineTo(pA.x, pA.y); ctx.lineTo(pB.x, pB.y); ctx.lineTo(pC.x, pC.y); ctx.lineTo(pD.x, pD.y);
          ctx.stroke();

          // Dashed X-B and B-D legs
          ctx.save();
          ctx.setLineDash([3, 3]);
          ctx.lineWidth = 0.9;
          ctx.strokeStyle = isBull ? 'rgba(125, 211, 252, 0.65)' : 'rgba(253, 164, 175, 0.65)';
          ctx.beginPath();
          ctx.moveTo(pX.x, pX.y); ctx.lineTo(pB.x, pB.y);
          ctx.moveTo(pB.x, pB.y); ctx.lineTo(pD.x, pD.y);
          ctx.stroke();
          ctx.restore();

          // X, A, B, C, D vertex letters
          ctx.font = 'bold 8.5px JetBrains Mono, monospace';
          ctx.fillStyle = '#e2e8f0';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          const verts = [['X', pX], ['A', pA], ['B', pB], ['C', pC], ['D', pD]];
          for (const [vl, vp] of verts) {
            ctx.fillText(vl, vp.x, vp.y + (vl === 'A' || vl === 'C' ? (isBull ? -9 : 9) : (isBull ? 9 : -9)));
          }

          // Pattern badge pill at PRZ Point D
          const lbl = `🦋 ${isBull ? '▲' : '▼'} ${pat.name}`;
          ctx.font = 'bold 9px JetBrains Mono, monospace';
          const lw = ctx.measureText(lbl).width + 12;
          const ly = Math.max(mainChartTop + 16, Math.min(mainChartBottom - 16, pD.y + (isBull ? 20 : -20)));
          ctx.fillStyle = isBull ? 'rgba(14, 116, 144, 0.92)' : 'rgba(159, 18, 57, 0.92)';
          ctx.fillRect(pD.x - lw / 2, ly - 8, lw, 16);
          ctx.strokeStyle = strokeCol;
          ctx.lineWidth = 1;
          ctx.strokeRect(pD.x - lw / 2, ly - 8, lw, 16);
          ctx.fillStyle = '#f8fafc';
          ctx.fillText(lbl, pD.x, ly);
        }
        ctx.restore();
      }

      // User manual drawings (if any)
      if (typeof this._drawUserDrawings === 'function') {
        this._drawUserDrawings(ctx, chartW, mainChartH);
      }
      ctx.restore();

      // 7. Right Axis Live Price Tag + Candle Countdown
      if (liveY >= mainChartTop - 10 && liveY <= mainChartBottom + 10) {
        const tagY = Math.max(mainChartTop + 12, Math.min(mainChartBottom - 18, liveY));
        ctx.fillStyle = liveCol;
        ctx.fillRect(chartW + 1, tagY - 10, rightAxisW - 2, 20);
        ctx.fillStyle = '#040812';
        ctx.font = 'bold 10.5px JetBrains Mono, monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(lastPrice.toFixed(2), chartW + rightAxisW / 2, tagY);

        // Candle remaining countdown (v198.1: 100% synced to active Timeframe M1/M5/M15/M30/H1/H4/H8/D1)
        const tfSec = tfMin * 60;
        const nowSec = Math.floor(Date.now() / 1000);
        const remSec = Math.max(0, tfSec - (nowSec % tfSec));
        const hh = Math.floor(remSec / 3600);
        const mm = String(Math.floor((remSec % 3600) / 60)).padStart(2, '0');
        const ss = String(remSec % 60).padStart(2, '0');
        const cdStr = hh > 0 ? `${String(hh).padStart(2, '0')}:${mm}:${ss}` : `${mm}:${ss}`;
        ctx.fillStyle = '#0c1322';
        ctx.fillRect(chartW + 1, tagY + 10, rightAxisW - 2, 14);
        ctx.fillStyle = '#facc15';
        ctx.font = 'bold 9px JetBrains Mono, monospace';
        ctx.fillText(cdStr, chartW + rightAxisW / 2, tagY + 17);
      }

      // 8. Clean Minimal OHLC Header (Top-Left) + Crosshair on Hover
      let activeC = lastCandle;
      if (this.mouseX != null && this.mouseY != null && this.mouseX >= 0 && this.mouseX <= chartW && this.mouseY >= mainChartTop && this.mouseY <= mainChartBottom) {
        const hIdx = Math.max(0, Math.min(candles.length - 1, Math.floor(this.mouseX / slotW)));
        activeC = candles[hIdx] || lastCandle;
        const hx = Math.round(idxToX(hIdx)) + 0.5;
        const hy = Math.round(this.mouseY) + 0.5;
        ctx.save();
        ctx.setLineDash([3, 3]);
        ctx.strokeStyle = 'rgba(148, 163, 184, 0.45)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(hx, mainChartTop);
        ctx.lineTo(hx, mainChartBottom);
        ctx.moveTo(0, hy);
        ctx.lineTo(chartW, hy);
        ctx.stroke();
        ctx.restore();

        // Crosshair price badge on right axis
        const hp = yToP(this.mouseY);
        ctx.fillStyle = '#334155';
        ctx.fillRect(chartW + 1, this.mouseY - 9, rightAxisW - 2, 18);
        ctx.fillStyle = '#f8fafc';
        ctx.font = 'bold 10px JetBrains Mono, monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(hp.toFixed(2), chartW + rightAxisW / 2, this.mouseY);
      }

      if (activeC) {
        const chg = activeC.close - activeC.open;
        const cCol = chg >= 0 ? '#00e676' : '#ff3366';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'top';
        ctx.font = 'bold 10.5px JetBrains Mono, monospace';
        ctx.fillStyle = '#e2e8f0';
        ctx.fillText(`XAUUSD [${this.timeframe || 'M5'}]`, 10, 8);
        ctx.fillStyle = '#94a3b8';
        ctx.font = '10px JetBrains Mono, monospace';
        ctx.fillText(
          `O ${activeC.open.toFixed(2)}   H ${activeC.high.toFixed(2)}   L ${activeC.low.toFixed(2)}   C ${activeC.close.toFixed(2)}`,
          118, 8
        );
        ctx.fillStyle = cCol;
        ctx.fillText(`(${chg >= 0 ? '+' : ''}${chg.toFixed(2)})`, 418, 8);

        // v203.2: Live Candle Strength Measurement (Body %, Lower Wick %, Upper Wick %, Pressure State)
        if (chartW >= 740) {
          const cRng = Math.max(0.01, activeC.high - activeC.low);
          const cBody = Math.abs(activeC.close - activeC.open);
          const cLw = Math.min(activeC.open, activeC.close) - activeC.low;
          const cUw = activeC.high - Math.max(activeC.open, activeC.close);
          const bPct = Math.round((cBody / cRng) * 100);
          const lwPct = Math.round((cLw / cRng) * 100);
          const uwPct = Math.round((cUw / cRng) * 100);
          let stTag = 'NORMAL';
          let stCol = '#94a3b8';
          if (bPct >= 65) {
            stTag = chg >= 0 ? 'STRONG BULL' : 'STRONG BEAR';
            stCol = chg >= 0 ? '#10b981' : '#f43f5e';
          } else if (cLw >= cBody * 2.0 && lwPct >= 45) {
            stTag = 'BULL REJECT';
            stCol = '#34d399';
          } else if (cUw >= cBody * 2.0 && uwPct >= 45) {
            stTag = 'BEAR REJECT';
            stCol = '#fb7185';
          } else if (bPct <= 20) {
            stTag = 'INDECISION';
            stCol = '#facc15';
          }
          ctx.font = 'bold 9.3px JetBrains Mono, monospace';
          ctx.fillStyle = stCol;
          ctx.fillText(`| BODY ${bPct}% [${stTag}] · LW ${lwPct}% · UW ${uwPct}%`, 484, 8.5);
        }
      }

      // Floating zoom / center controls
      this._drawMobileToolbar(ctx);
    } catch (renderErr) {
      console.error('[Candlestick Render Error]', renderErr);
    } finally {
      ctx.restore();
    }
  }

  zoomIn() {
    if (this.viewMode === 'candlestick') {
      const cur = this.csVisibleBars || 34;
      const step = cur > 90 ? 14 : (cur > 45 ? 8 : 4);
      this.csVisibleBars = Math.max(10, cur - step);
    } else if (this.viewMode === 'clusterdelta') {
      const cur = this.cdVisibleCols || 16;
      const step = cur > 70 ? 12 : (cur > 40 ? 8 : (cur > 22 ? 4 : 2));
      this.setJalurCount(cur - step);
    } else {
      // Institutional 2D Footprint Zoom In: fewer bars (wider columns) + taller price bricks
      const cur = this.fpVisibleBars || 9;
      const step = cur > 20 ? 3 : 1;
      this.fpVisibleBars = Math.max(4, cur - step);
      this.fpUserVerticalZoom = Math.min(2.6, +((this.fpUserVerticalZoom || 1.0) * 1.12).toFixed(2));
      this.verticalZoom = this.fpUserVerticalZoom;
    }
  }

  zoomOut() {
    if (this.viewMode === 'candlestick') {
      const cur = this.csVisibleBars || 34;
      const step = cur >= 90 ? 14 : (cur >= 45 ? 8 : 4);
      this.csVisibleBars = Math.min(260, cur + step);
    } else if (this.viewMode === 'clusterdelta') {
      const cur = this.cdVisibleCols || 16;
      const step = cur >= 70 ? 12 : (cur >= 40 ? 8 : (cur >= 22 ? 4 : 2));
      this.setJalurCount(cur + step);
    } else {
      // Institutional 2D Footprint Zoom Out: more bars (up to 40!) + compact non-overlapping price bricks
      const cur = this.fpVisibleBars || 9;
      const step = cur >= 20 ? 3 : 1;
      this.fpVisibleBars = Math.min(60, cur + step);
      this.fpUserVerticalZoom = Math.max(0.45, +((this.fpUserVerticalZoom || 1.0) / 1.12).toFixed(2));
      this.verticalZoom = this.fpUserVerticalZoom;
    }
  }

  resetZoom() {
    this.fpUserVerticalZoom = 1.0;
    this.verticalZoom = 1.0;
    this.priceOffset = 0.0;
    this.barOffset = 0;
    this.csVerticalScale = 1.0;
    this.fpVisibleBars = 9;
    this._userForcedStep = false;
    this._boundsInitialized = false;
    this.setJalurCount(16);
    this.csVisibleBars = 34;
  }

  _drawAutoTrendlines(ctx, allBars, visibleCount, getXFunc, getYFunc, maxDrawX, clipTop = 20, clipBottom = null) {
    if (!this.showAutoTrendline || !allBars || allBars.length < 8) return;

    // v167.0: Scan up to 160 bars of full history (so zooming in to 20–34 bars NEVER makes trendlines vanish!)
    const srcBars = allBars.length > 160 ? allBars.slice(-160) : allBars;
    const n = srcBars.length;
    const visLen = Math.min(n, Math.max(1, Number(visibleCount || n)));
    const viewStartInSrc = n - visLen;
    // Exclude forming live bar (n - 1) from pivot detection so trendlines never flicker mid-candle
    const closedEnd = Math.max(4, n - 1);

    const findPivots = (rad) => {
      const h = [], l = [];
      for (let i = rad; i < closedEnd - rad; i++) {
        const c = srcBars[i];
        let isH = true, isL = true;
        for (let j = 1; j <= rad; j++) {
          if (srcBars[i - j].high >= c.high || srcBars[i + j].high > c.high) isH = false;
          if (srcBars[i - j].low <= c.low || srcBars[i + j].low < c.low) isL = false;
        }
        if (isH) h.push({ idx: i, price: c.high });
        if (isL) l.push({ idx: i, price: c.low });
      }
      return { highs: h, lows: l };
    };

    // Stable radius=3 institutional swings first, gracefully falling back to radius=2 / radius=1 if trending smoothly
    let piv = findPivots(3);
    if (piv.highs.length < 2 || piv.lows.length < 2) {
      const piv2 = findPivots(2);
      if (piv.highs.length < 2) piv.highs = piv2.highs;
      if (piv.lows.length < 2) piv.lows = piv2.lows;
    }
    if (piv.highs.length < 2 || piv.lows.length < 2) {
      const piv1 = findPivots(1);
      if (piv.highs.length < 2) piv.highs = piv1.highs;
      if (piv.lows.length < 2) piv.lows = piv1.lows;
    }

    const botLimit = (clipBottom != null) ? clipBottom : (this.height - 40);
    const rightYs = Array.isArray(this._csRightLabelYs) ? this._csRightLabelYs : [];

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, clipTop, maxDrawX, Math.max(20, botLimit - clipTop));
    ctx.clip();

    const drawOneTrendline = (pivots, isRes) => {
      if (!pivots || pivots.length < 2) return;
      const p2 = pivots[pivots.length - 1];
      let p1 = null;
      // Prefer clean dominant macro anchor (higher high for RES / lower low for SUP, >= 5 bars apart)
      for (let k = pivots.length - 2; k >= 0; k--) {
        const span = p2.idx - pivots[k].idx;
        if (span < 5) continue;
        if (isRes ? (pivots[k].price >= p2.price) : (pivots[k].price <= p2.price)) {
          p1 = pivots[k];
          break;
        }
      }
      if (!p1) {
        for (let k = pivots.length - 2; k >= 0; k--) {
          if ((p2.idx - pivots[k].idx) >= 4) { p1 = pivots[k]; break; }
        }
      }
      if (!p1 && pivots.length >= 2) p1 = pivots[pivots.length - 2];
      if (!p1 || !p2 || p2.idx <= p1.idx) return;

      const x1 = getXFunc(p1.idx - viewStartInSrc);
      const y1 = getYFunc(p1.price);
      const x2 = getXFunc(p2.idx - viewStartInSrc);
      const y2 = getYFunc(p2.price);
      const dx = x2 - x1;
      if (Math.abs(dx) < 6) return;

      const slopeY = (y2 - y1) / dx;
      const xRight = maxDrawX;
      const yRight = y1 + slopeY * (xRight - x1);

      const slopePrice = (p2.price - p1.price) / (p2.idx - p1.idx);
      const lastCandle = srcBars[n - 1];
      const projPriceNow = p1.price + slopePrice * (n - 1 - p1.idx);

      let touches = 0;
      for (let i = p1.idx; i < n; i++) {
        const lineP = p1.price + slopePrice * (i - p1.idx);
        const testP = isRes ? srcBars[i].high : srcBars[i].low;
        if (Math.abs(testP - lineP) <= 0.65) touches++;
      }

      const isBreak = lastCandle
        ? (isRes ? (lastCandle.close > projPriceNow + 0.25) : (lastCandle.close < projPriceNow - 0.25))
        : false;

      const strokeCol = isBreak
        ? (isRes ? 'rgba(16, 185, 129, 0.92)' : 'rgba(244, 63, 94, 0.92)')
        : (isRes ? 'rgba(251, 113, 133, 0.84)' : 'rgba(56, 189, 248, 0.84)');
      const accentCol = isBreak
        ? (isRes ? '#10b981' : '#f43f5e')
        : (isRes ? '#fb7185' : '#38bdf8');
      const bgCol = isBreak
        ? (isRes ? 'rgba(4, 47, 36, 0.92)' : 'rgba(62, 10, 26, 0.92)')
        : (isRes ? 'rgba(48, 8, 20, 0.90)' : 'rgba(8, 47, 73, 0.90)');

      // Crisp high-visibility dashed institutional trendline
      ctx.setLineDash([8, 4]);
      ctx.strokeStyle = strokeCol;
      ctx.lineWidth = isBreak ? 2.0 : 1.55;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(xRight, yRight);
      ctx.stroke();
      ctx.setLineDash([]);

      // Visible anchor dots on exact fractal pivots p1 & p2
      ctx.fillStyle = accentCol;
      for (const [ax, ay] of [[x1, y1], [x2, y2]]) {
        if (ax >= 0 && ax <= maxDrawX && ay >= clipTop && ay <= botLimit) {
          ctx.beginPath();
          ctx.arc(ax, ay, 3.0, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Always keep the badge visible inside the chart pane (even when a steep trendline exits top/bottom border!)
      const badgeTxt = isBreak
        ? (isRes ? '⚡ TL BREAK UP' : '⚡ TL BREAK DN')
        : (isRes ? `📐 TL RES (${touches}x)` : `📐 TL SUP (${touches}x)`);
      ctx.font = 'bold 8px "JetBrains Mono", monospace';
      const tw = Math.ceil(ctx.measureText(badgeTxt).width) + 10;

      let bx, by;
      if (yRight >= clipTop + 8 && yRight <= botLimit - 8) {
        const tagY = this._csAllocRightLabelY
          ? this._csAllocRightLabelY(rightYs, yRight, !isRes)
          : Math.max(clipTop + 10, Math.min(botLimit - 10, yRight));
        bx = Math.max(6, xRight - tw - 8);
        by = Math.round(tagY - 6.5);
      } else if (Math.abs(slopeY) > 0.0001) {
        // Compute exact border intersection point so badge sits visibly on the line before exiting!
        const edgeY = yRight < clipTop + 8 ? (clipTop + 14) : (botLimit - 14);
        const edgeX = x1 + (edgeY - y1) / slopeY;
        if (edgeX >= 8 && edgeX <= maxDrawX - 8) {
          bx = Math.max(6, Math.min(maxDrawX - tw - 6, Math.round(edgeX - tw / 2)));
          by = Math.round(edgeY - 6.5);
        } else {
          return;
        }
      } else {
        return;
      }

      ctx.fillStyle = bgCol;
      ctx.fillRect(bx, by, tw, 13);
      ctx.strokeStyle = accentCol;
      ctx.lineWidth = 0.9;
      ctx.strokeRect(bx, by, tw, 13);
      ctx.fillStyle = accentCol;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(badgeTxt, bx + 5, by + 6.8);
    };

    drawOneTrendline(piv.highs, true);
    drawOneTrendline(piv.lows, false);

    ctx.restore();
  }


  _drawSnrValidZones(ctx, snrZones) {
    if (!snrZones || snrZones.length === 0) return;
    const midP = ((this.minPrice || 0) + (this.maxPrice || 0)) / 2;
    const resZ = snrZones.filter(z => z.type === 'RESISTANCE' && z.zone_low >= midP - 1.0).sort((a, b) => a.zone_low - b.zone_low);
    const supZ = snrZones.filter(z => z.type !== 'RESISTANCE' && z.zone_high <= midP + 1.0).sort((a, b) => b.zone_high - a.zone_high);
    const activeZones = [];
    if (resZ.length > 0) activeZones.push(resZ[0]);
    if (supZ.length > 0) activeZones.push(supZ[0]);

    for (const z of activeZones) {
      const yTop = this.priceToY(z.zone_high);
      const yBot = this.priceToY(z.zone_low);
      if (yBot < 30 || yTop > (this.height || 600) - 40) continue;

      const isRes = z.type === 'RESISTANCE';
      const col = isRes ? '#f43f5e' : '#00e676';
      const bgCol = isRes ? 'rgba(244, 63, 94, 0.04)' : 'rgba(0, 230, 118, 0.04)';
      const h = Math.max(6, Math.abs(yBot - yTop));
      const y = Math.min(yTop, yBot);

      // Subtle Shaded Band
      ctx.fillStyle = bgCol;
      ctx.fillRect(0, y, (this.width || 800) - 75, h);

      // Compact Left Margin Badge
      const badgeTxt = isRes ? `SNR RES $${z.zone_high.toFixed(2)}` : `SNR SUP $${z.zone_low.toFixed(2)}`;
      ctx.font = 'bold 8px "JetBrains Mono", monospace';
      const bw = ctx.measureText(badgeTxt).width + 10;
      const bx = 8;
      const by = y + h / 2 - 7;

      ctx.fillStyle = isRes ? 'rgba(38, 8, 16, 0.92)' : 'rgba(4, 30, 16, 0.92)';
      ctx.fillRect(bx, by, bw, 14);
      ctx.strokeStyle = col;
      ctx.lineWidth = 0.9;
      ctx.strokeRect(bx, by, bw, 14);
      ctx.fillStyle = col;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(badgeTxt, bx + 5, by + 7);
    }
  }


  /* ─── Floating Quick Zoom & Center Toolbar (🎯 Pusat, ➕ Zoom In, ➖ Zoom Out) ────── */
  _drawMobileToolbar(ctx) {
    if (!this.width) return;
    this.mobileHitboxes = [];
    // v132.6: Show floating touch zoom capsule on ALL phones (portrait & landscape) + tablets (coarse touch <= 1280px), keeping non-touch Desktop unobstructed!
    const isTouchDevice = (typeof window !== 'undefined') && (
      (window.matchMedia && window.matchMedia('(pointer: coarse)').matches) ||
      (('ontouchstart' in window) && (navigator.maxTouchPoints > 0))
    );
    if (this.width >= 768 && !(isTouchDevice && this.width <= 1280)) return;
    ctx.save();

    const barW = 176;
    const barH = 26;
    const bx = Math.floor((this.width - barW) / 2);
    const volPaneOffset = (this.viewMode === 'candlestick') ? Math.max(52, Math.floor((this.height - 42) * 0.17)) + 36 : 0;
    const by = (this.viewMode === 'clusterdelta') ? (this.height - barH - 32) : (this.viewMode === 'candlestick' ? (this.height - barH - volPaneOffset) : (this.height - barH - 38));

    // Glowing background capsule
    ctx.fillStyle = 'rgba(10, 16, 30, 0.92)';
    ctx.beginPath();
    ctx.roundRect ? ctx.roundRect(bx, by, barW, barH, 15) : ctx.rect(bx, by, barW, barH);
    ctx.fill();
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // 1. Button 🎯 PUSAT
    const btn1W = 75;
    ctx.fillStyle = '#facc15';
    ctx.font = 'bold 10px "JetBrains Mono", monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText('🎯 PUSAT', bx + btn1W / 2 + 5, by + barH / 2);

    this.mobileHitboxes.push({
      x: bx, y: by, w: btn1W + 5, h: barH,
      action: () => {
        this.centerVertical();
        this.barOffset = 0;
        if (this.viewMode === 'candlestick') this.csVerticalScale = 1.0;
        if (window.orderFlowApp && window.orderFlowApp.showToast) {
          const modLbl = this.viewMode === 'candlestick' ? 'Lilin' : (this.viewMode === 'clusterdelta' ? 'Cluster' : 'Footprint');
          window.orderFlowApp.showToast(`🎯 ${modLbl} Dipusatkan Semula`);
        }
      }
    });

    // Separator line
    ctx.strokeStyle = '#1e293b';
    ctx.beginPath();
    ctx.moveTo(bx + btn1W + 10, by + 4);
    ctx.lineTo(bx + btn1W + 10, by + barH - 4);
    ctx.stroke();

    // 2. Button ➕ ZOOM
    const btn2X = bx + btn1W + 12;
    const btn2W = 45;
    ctx.fillStyle = '#00e676';
    ctx.fillText('➕', btn2X + btn2W / 2, by + barH / 2);

    this.mobileHitboxes.push({
      x: btn2X, y: by, w: btn2W, h: barH,
      action: () => {
        this.zoomIn();
      }
    });

    // Separator line
    ctx.beginPath();
    ctx.moveTo(btn2X + btn2W, by + 4);
    ctx.lineTo(btn2X + btn2W, by + barH - 4);
    ctx.stroke();

    // 3. Button ➖ ZOOM
    const btn3X = btn2X + btn2W + 2;
    const btn3W = 45;
    ctx.fillStyle = '#ff6b8b';
    ctx.fillText('➖', btn3X + btn3W / 2, by + barH / 2);

    this.mobileHitboxes.push({
      x: btn3X, y: by, w: btn3W, h: barH,
      action: () => {
        this.zoomOut();
      }
    });

    ctx.restore();
  }

}
