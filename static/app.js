(() => {
  const $ = (id) => document.getElementById(id);

  const state = {
    bootstrap: null,
    payload: null, // current live game payload
    selectedSq: null,
    flipped: false,
    tabletopRotated: true, // applies to With Friends (pvp): top side rotated 180 deg
    selectedAiLevel: 1,
    lan: {
      code: null,
      yourColor: null,
      eventSource: null,
    },
    replay: {
      active: false,
      index: 0, // 0 = initial_fen, k = after moves[k-1]
    },
    drag: {
      active: false,
      fromSq: null,
      moved: false,
    },
  };

  async function api(url, method = "GET", body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Request failed (${res.status})`);
    }
    return data;
  }

  function parseFenBoard(fen) {
    const boardPart = fen.split(" ")[0];
    const ranks = boardPart.split("/");
    const grid = {};
    for (let r = 0; r < 8; r++) {
      let c = 0;
      for (const ch of ranks[r]) {
        if (/\d/.test(ch)) {
          c += Number(ch);
        } else {
          const sq = `${"abcdefgh"[c]}${8 - r}`;
          grid[sq] = ch;
          c += 1;
        }
      }
    }
    return grid;
  }

  function isWhitePiece(ch) {
    return ch && ch === ch.toUpperCase();
  }

  function currentDisplayFen() {
    if (!state.payload) return "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    if (!state.replay.active) return state.payload.game.current_fen;
    if (state.replay.index === 0) return state.payload.game.initial_fen;
    return state.payload.moves[state.replay.index - 1].fen_after;
  }

  function shouldRotatePiece(pieceChar) {
    if (!state.payload) return false;
    if (state.payload.game.mode !== "pvp" || !state.tabletopRotated) return false;
    // Rotate pieces belonging to the player at the TOP of the fixed board
    const topColor = state.flipped ? "w" : "b";
    const pieceColor = isWhitePiece(pieceChar) ? "w" : "b";
    return pieceColor === topColor;
  }

  function canInteractSquare(sq, grid) {
    if (!state.payload || state.replay.active) return false;
    const g = state.payload.game;
    if (g.status !== "in_progress") return false;

    const turn = state.payload.turn;
    if (g.mode === "ai") {
      const humanColor = g.white_is_bot ? "b" : "w";
      if (turn !== humanColor) return false;
    } else if (g.mode === "lan") {
      if (state.lan.yourColor && turn !== state.lan.yourColor) return false;
    }

    const piece = grid[sq];
    if (!piece) return false;
    return (isWhitePiece(piece) ? "w" : "b") === turn;
  }

  function renderBoard() {
    const boardEl = $("boardGrid");
    boardEl.innerHTML = "";

    const fen = currentDisplayFen();
    const grid = parseFenBoard(fen);
    const legalMoves = !state.replay.active && state.payload ? state.payload.legal_moves : {};
    const activeMoves = state.selectedSq ? legalMoves[state.selectedSq] || [] : [];
    const targetsMap = new Map();
    for (const mv of activeMoves) {
      if (!targetsMap.has(mv.to)) targetsMap.set(mv.to, mv);
    }

    let lastMove = state.payload ? state.payload.last_move : null;
    if (state.replay.active) {
      if (state.replay.index === 0) {
        lastMove = null;
      } else {
        const uci = state.payload.moves[state.replay.index - 1].move_uci;
        lastMove = { from: uci.slice(0, 2), to: uci.slice(2, 4) };
      }
    }

    const checkSq = !state.replay.active && state.payload ? state.payload.check_square : null;

    for (let vr = 0; vr < 8; vr++) {
      for (let vc = 0; vc < 8; vc++) {
        const row = state.flipped ? 7 - vr : vr;
        const col = state.flipped ? 7 - vc : vc;
        const sq = `${"abcdefgh"[col]}${8 - row}`;
        const isLight = (row + col) % 2 === 0;

        const sqEl = document.createElement("div");
        sqEl.className = `square ${isLight ? "light" : "dark"}`;
        sqEl.dataset.sq = sq;

        if (lastMove && (sq === lastMove.from || sq === lastMove.to)) {
          sqEl.classList.add("last-move");
        }
        if (state.selectedSq === sq) {
          sqEl.classList.add("selected");
        }
        if (checkSq && sq === checkSq) {
          sqEl.classList.add("in-check");
        }

        if (vc === 0) {
          const rLbl = document.createElement("span");
          rLbl.className = "coord-rank";
          rLbl.textContent = String(8 - row);
          sqEl.appendChild(rLbl);
        }
        if (vr === 7) {
          const fLbl = document.createElement("span");
          fLbl.className = "coord-file";
          fLbl.textContent = "abcdefgh"[col];
          sqEl.appendChild(fLbl);
        }

        const legalTarget = targetsMap.get(sq);
        if (legalTarget) {
          const ind = document.createElement("span");
          if (legalTarget.is_castling) {
            ind.className = "legal-castle";
          } else {
            ind.className = legalTarget.is_capture || grid[sq] ? "legal-ring" : "legal-dot";
          }
          sqEl.appendChild(ind);
        }

        const piece = grid[sq];
        if (piece) {
          const wrap = document.createElement("div");
          wrap.className = "piece-wrap";
          if (shouldRotatePiece(piece)) {
            wrap.classList.add("piece-rotated");
          }
          wrap.innerHTML = window.ChessPieces.getSvg(piece);
          sqEl.appendChild(wrap);
        }

        boardEl.appendChild(sqEl);
      }
    }
  }

  function renderPlayersAndStatus() {
    if (!state.payload) return;
    const g = state.payload.game;
    const turn = state.payload.turn;
    const topIsWhite = state.flipped;

    const topName = topIsWhite ? g.white_name : g.black_name;
    const topElo = topIsWhite ? g.white_elo : g.black_elo;
    const botName = topIsWhite ? g.black_name : g.white_name;
    const botElo = topIsWhite ? g.black_elo : g.white_elo;

    $("topPlayerName").textContent = topName;
    $("topPlayerElo").textContent = `${topElo} Elo`;
    $("topColorPip").className = `color-pip ${topIsWhite ? "pip-w" : "pip-b"}`;

    $("bottomPlayerName").textContent = botName;
    $("bottomPlayerElo").textContent = `${botElo} Elo`;
    $("bottomColorPip").className = `color-pip ${topIsWhite ? "pip-b" : "pip-w"}`;

    const isLive = g.status === "in_progress" && !state.replay.active;
    $("topTurnDot").hidden = !(isLive && ((topIsWhite && turn === "w") || (!topIsWhite && turn === "b")));
    $("bottomTurnDot").hidden = !(isLive && ((topIsWhite && turn === "b") || (!topIsWhite && turn === "w")));

    // Captured pieces
    const cap = state.payload.captured;
    const renderCap = (el, pieces, adv) => {
      el.innerHTML = "";
      for (const p of pieces) {
        const div = document.createElement("div");
        div.className = "captured-piece";
        div.innerHTML = window.ChessPieces.getSvg(p);
        el.appendChild(div);
      }
      if (adv > 0) {
        const tag = document.createElement("span");
        tag.className = "advantage-tag";
        tag.textContent = `+${adv}`;
        el.appendChild(tag);
      }
    };
    const wAdv = cap.advantage_white;
    if (topIsWhite) {
      renderCap($("topCaptured"), cap.captured_by_white, wAdv > 0 ? wAdv : 0);
      renderCap($("bottomCaptured"), cap.captured_by_black, wAdv < 0 ? -wAdv : 0);
    } else {
      renderCap($("topCaptured"), cap.captured_by_black, wAdv < 0 ? -wAdv : 0);
      renderCap($("bottomCaptured"), cap.captured_by_white, wAdv > 0 ? wAdv : 0);
    }

    // Mode badge & status
    if (g.mode === "pvp") {
      $("modeBadge").textContent = state.tabletopRotated
        ? "With Friends (Fixed Tabletop • 180° Top)"
        : "With Friends (2P)";
      $("btnFlipOrRotate").textContent = state.tabletopRotated ? "180° Top: ON" : "180° Top: OFF";
      $("dockFlipLabel").textContent = "180°";
    } else if (g.mode === "ai") {
      $("modeBadge").textContent = `With Computer • Level ${g.ai_level} (${g.ai_elo} Elo)`;
      $("btnFlipOrRotate").textContent = "Flip Board";
      $("dockFlipLabel").textContent = "Flip";
    } else {
      $("modeBadge").textContent = `LAN 2-Player • Room ${g.room_code || ""}`;
      $("btnFlipOrRotate").textContent = "Flip Board";
      $("dockFlipLabel").textContent = "Flip";
    }

    // Room info card
    if (g.mode === "lan" && g.room_code) {
      $("roomInfoCard").hidden = false;
      $("roomCodeText").textContent = g.room_code;
      const base = `${window.location.origin}/?room=${g.room_code}`;
      $("roomShareHint").textContent = `Playing as ${state.lan.yourColor === "w" ? "White" : "Black"} • ${base}`;
    } else {
      $("roomInfoCard").hidden = true;
    }

    // Status text
    if (state.replay.active) {
      $("statusBanner").textContent = `Viewing SQL Replay (Move ${state.replay.index} of ${state.payload.moves.length})`;
    } else if (g.status === "in_progress") {
      const sideLabel = turn === "w" ? `${g.white_name} (White)` : `${g.black_name} (Black)`;
      $("statusBanner").textContent = state.payload.in_check ? `${sideLabel} to move — CHECK!` : `${sideLabel} to move`;
    } else if (g.status === "white_win") {
      $("statusBanner").textContent = `${g.white_name} (White) wins by ${g.result_reason}!`;
    } else if (g.status === "black_win") {
      $("statusBanner").textContent = `${g.black_name} (Black) wins by ${g.result_reason}!`;
    } else {
      $("statusBanner").textContent = `Draw by ${g.result_reason}.`;
    }

    // Controls enablement
    const activePlay = g.status === "in_progress" && !state.replay.active;
    $("btnUndo").disabled = !activePlay || g.mode === "lan" || state.payload.moves.length === 0;
    $("dockUndo").disabled = $("btnUndo").disabled;
    $("btnDraw").disabled = !activePlay;
    $("btnResign").disabled = !activePlay;

    // Replay bar
    $("replayBar").hidden = !state.replay.active;
    if (state.replay.active) {
      $("replayLabel").textContent = `Replay ${state.replay.index} / ${state.payload.moves.length}`;
    }
  }

  function renderMoves() {
    const list = $("movesList");
    list.innerHTML = "";
    if (!state.payload) return;
    const moves = state.payload.moves;
    $("moveCountBadge").textContent = `${moves.length} moves`;

    for (let i = 0; i < moves.length; i += 2) {
      const row = document.createElement("div");
      row.className = "move-row";

      const num = document.createElement("span");
      num.className = "move-num";
      num.textContent = `${Math.floor(i / 2) + 1}.`;
      row.appendChild(num);

      for (const offset of [0, 1]) {
        const idx = i + offset;
        const cell = document.createElement("span");
        cell.className = "move-cell";
        if (idx < moves.length) {
          cell.textContent = moves[idx].san;
          const plyIdx = idx + 1;
          if ((state.replay.active && state.replay.index === plyIdx) || (!state.replay.active && plyIdx === moves.length)) {
            cell.classList.add("active");
          }
          cell.addEventListener("click", () => {
            state.replay.active = true;
            state.replay.index = plyIdx;
            state.selectedSq = null;
            renderAll();
          });
        }
        row.appendChild(cell);
      }
      list.appendChild(row);
    }
    list.scrollTop = list.scrollHeight;
  }

  function renderAll() {
    renderBoard();
    renderPlayersAndStatus();
    renderMoves();
  }

  function applyNewPayload(payload, { orientForUser = false } = {}) {
    state.payload = payload;
    state.selectedSq = null;
    state.replay.active = false;
    state.replay.index = payload.moves.length;

    if (orientForUser) {
      const g = payload.game;
      if (g.mode === "pvp") {
        // With Friends stays fixed (White at bottom, Black rotated 180° at top)
        state.flipped = false;
        state.tabletopRotated = g.tabletop_rotated;
      } else if (g.mode === "ai") {
        state.flipped = Boolean(g.white_is_bot);
      } else if (g.mode === "lan" && state.lan.yourColor) {
        state.flipped = state.lan.yourColor === "b";
      }
    }
    renderAll();
  }

  async function submitMove(fromSq, toSq) {
    const legal = state.payload.legal_moves[fromSq] || [];
    const matching = legal.filter((m) => m.to === toSq);
    if (!matching.length) return;

    let chosen = matching[0];
    if (matching.length > 1) {
      chosen = await promptPromotion(matching);
      if (!chosen) return;
    }

    state.selectedSq = null;
    try {
      if (state.payload.game.mode === "ai") {
        $("statusBanner").textContent = "Computer is thinking…";
      }

      if (state.payload.game.mode === "lan") {
        const res = await api("/api/lan/move", "POST", {
          code: state.lan.code,
          uci: chosen.uci,
          side: state.lan.yourColor,
        });
        applyNewPayload(res.state);
      } else {
        const res = await api(`/api/games/${state.payload.game.id}/move`, "POST", {
          uci: chosen.uci,
        });
        applyNewPayload(res);
      }
    } catch (err) {
      $("statusBanner").textContent = err.message;
      renderBoard();
    }
  }

  function promptPromotion(matchingMoves) {
    return new Promise((resolve) => {
      const modal = $("promoModal");
      const container = $("promoChoices");
      container.innerHTML = "";
      const isWhite = state.payload.turn === "w";
      for (const mv of matchingMoves) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "promo-btn";
        const pieceChar = isWhite ? mv.promotion.toUpperCase() : mv.promotion.toLowerCase();
        btn.innerHTML = window.ChessPieces.getSvg(pieceChar);
        btn.addEventListener("click", () => {
          modal.hidden = true;
          resolve(mv);
        });
        container.appendChild(btn);
      }
      modal.hidden = false;
    });
  }

  function resolveCastlingRookDrop(fromSq, toSq) {
    const rookToKingDest = {
      "e1:h1": "g1",
      "e1:a1": "c1",
      "e8:h8": "g8",
      "e8:a8": "c8",
    };
    const mapped = rookToKingDest[`${fromSq}:${toSq}`];
    if (!mapped) return toSq;
    const legal = state.payload.legal_moves[fromSq] || [];
    return legal.some((m) => m.to === mapped && m.is_castling) ? mapped : toSq;
  }

  function sqFromPoint(clientX, clientY) {
    const el = document.elementFromPoint(clientX, clientY);
    const sqEl = el ? el.closest(".square") : null;
    return sqEl ? sqEl.dataset.sq : null;
  }

  function setupBoardPointerEvents() {
    const boardEl = $("boardGrid");
    const ghost = $("dragGhost");
    let startX = 0;
    let startY = 0;

    boardEl.addEventListener("pointerdown", (e) => {
      if (!state.payload || state.replay.active) return;
      const sqEl = e.target.closest(".square");
      if (!sqEl) return;
      const sq = sqEl.dataset.sq;
      const grid = parseFenBoard(currentDisplayFen());

      // If a piece is already selected and user taps a legal destination, move immediately
      if (state.selectedSq && state.selectedSq !== sq) {
        const legal = state.payload.legal_moves[state.selectedSq] || [];
        if (legal.some((m) => m.to === sq)) {
          submitMove(state.selectedSq, sq);
          return;
        }
      }

      if (!canInteractSquare(sq, grid)) {
        state.selectedSq = null;
        renderBoard();
        return;
      }

      state.selectedSq = sq;
      state.drag.active = true;
      state.drag.fromSq = sq;
      state.drag.moved = false;
      startX = e.clientX;
      startY = e.clientY;
      renderBoard();

      const piece = grid[sq];
      ghost.innerHTML = window.ChessPieces.getSvg(piece);
      ghost.style.transform = shouldRotatePiece(piece)
        ? "translate(-50%, -50%) rotate(180deg)"
        : "translate(-50%, -50%)";
      boardEl.setPointerCapture(e.pointerId);
    });

    boardEl.addEventListener("pointermove", (e) => {
      if (!state.drag.active) return;
      if (Math.hypot(e.clientX - startX, e.clientY - startY) > 6) {
        state.drag.moved = true;
        ghost.hidden = false;
        ghost.style.left = `${e.clientX}px`;
        ghost.style.top = `${e.clientY}px`;
        const srcEl = boardEl.querySelector(`[data-sq="${state.drag.fromSq}"]`);
        if (srcEl) srcEl.classList.add("dragging");
      }
    });

    const endDrag = (e) => {
      if (!state.drag.active) return;
      const fromSq = state.drag.fromSq;
      const moved = state.drag.moved;
      state.drag.active = false;
      state.drag.fromSq = null;
      state.drag.moved = false;
      ghost.hidden = true;

      if (moved) {
        const rawTo = sqFromPoint(e.clientX, e.clientY);
        const toSq = rawTo ? resolveCastlingRookDrop(fromSq, rawTo) : null;
        if (toSq && toSq !== fromSq) {
          const legal = state.payload.legal_moves[fromSq] || [];
          if (legal.some((m) => m.to === toSq)) {
            submitMove(fromSq, toSq);
            return;
          }
        }
        renderBoard();
      }
    };

    boardEl.addEventListener("pointerup", endDrag);
    boardEl.addEventListener("pointercancel", endDrag);
  }

  function closeLanStream() {
    if (state.lan.eventSource) {
      state.lan.eventSource.close();
      state.lan.eventSource = null;
    }
  }

  function connectLanStream(code) {
    closeLanStream();
    const es = new EventSource(`/api/lan/stream?code=${encodeURIComponent(code)}`);
    state.lan.eventSource = es;

    es.addEventListener("game_start", (ev) => {
      const data = JSON.parse(ev.data);
      $("modesModal").hidden = true;
      $("lanWaitingBox").hidden = true;
      applyNewPayload(data.state, { orientForUser: true });
    });

    es.addEventListener("game_update", (ev) => {
      const data = JSON.parse(ev.data);
      $("drawOfferBar").hidden = true;
      applyNewPayload(data.state);
    });

    es.addEventListener("draw_offer", (ev) => {
      const data = JSON.parse(ev.data);
      if (data.from_side !== state.lan.yourColor) {
        $("drawOfferBar").hidden = false;
      }
    });

    es.addEventListener("draw_decline", () => {
      $("drawOfferBar").hidden = true;
      $("statusBanner").textContent = "Draw offer declined.";
    });
  }

  function renderAiLevelCards(levels) {
    const grid = $("aiLevelsGrid");
    grid.innerHTML = "";
    for (const cfg of levels) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `ai-level-card ${cfg.level === state.selectedAiLevel ? "selected" : ""}`;
      btn.innerHTML = `<strong>Lvl ${cfg.level}: ${cfg.name}</strong><span>${cfg.elo} Elo</span>`;
      btn.addEventListener("click", () => {
        state.selectedAiLevel = cfg.level;
        renderAiLevelCards(levels);
      });
      grid.appendChild(btn);
    }
  }

  async function openSavedGamesModal() {
    const data = await api("/api/games");
    const box = $("savedGamesList");
    if (!data.games.length) {
      box.innerHTML = "<p class='tab-desc'>No games saved in SQLite yet.</p>";
      $("savedModal").hidden = false;
      return;
    }

    const rows = data.games.map((g) => {
      const statusTxt = g.status === "in_progress" ? "In Progress" : `${g.status} (${g.result_reason})`;
      const modeTxt = g.mode === "ai" ? `AI ${g.ai_elo}` : g.mode.toUpperCase();
      return `
        <tr>
          <td>#${g.id}</td>
          <td>${modeTxt}</td>
          <td>${g.white_name} vs ${g.black_name}</td>
          <td>${g.move_count}</td>
          <td>${statusTxt}</td>
          <td>
            <button class="btn btn-primary btn-sm" data-load-game="${g.id}" data-replay="0">
              ${g.status === "in_progress" && g.mode !== "lan" ? "Resume" : "Replay"}
            </button>
          </td>
        </tr>
      `;
    }).join("");

    box.innerHTML = `
      <table class="data-table">
        <thead><tr><th>ID</th><th>Mode</th><th>Players</th><th>Moves</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    `;

    box.querySelectorAll("[data-load-game]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const gid = btn.getAttribute("data-load-game");
        const payload = await api(`/api/games/${gid}`);
        closeLanStream();
        state.lan.code = null;
        state.lan.yourColor = null;
        applyNewPayload(payload, { orientForUser: true });
        if (payload.game.status !== "in_progress" || payload.game.mode === "lan") {
          state.replay.active = true;
          state.replay.index = payload.moves.length;
          renderAll();
        }
        $("savedModal").hidden = true;
      });
    });

    $("savedModal").hidden = false;
  }

  async function openLeaderboardModal() {
    const data = await api("/api/leaderboard");
    const box = $("leaderboardList");
    const rows = data.players.map((p, i) => `
      <tr>
        <td>${i + 1}</td>
        <td>${p.username} ${p.is_bot ? "<small>(Bot)</small>" : ""}</td>
        <td><strong>${p.elo_rating}</strong></td>
        <td>${p.wins} / ${p.losses} / ${p.draws}</td>
        <td>${p.games_played}</td>
      </tr>
    `).join("");

    box.innerHTML = `
      <table class="data-table">
        <thead><tr><th>#</th><th>Player</th><th>Elo</th><th>W / L / D</th><th>Games</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    `;
    $("leaderboardModal").hidden = false;
  }

  function wireControls() {
    // Modal close buttons
    document.querySelectorAll("[data-close]").forEach((btn) => {
      btn.addEventListener("click", () => {
        $(btn.getAttribute("data-close")).hidden = true;
      });
    });

    // Mode tabs
    document.querySelectorAll(".mode-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".mode-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        const target = tab.dataset.tab;
        ["pvp", "ai", "lan"].forEach((id) => {
          $(`tab-${id}`).hidden = id !== target;
        });
      });
    });

    $("btnOpenModes").addEventListener("click", () => ($("modesModal").hidden = false));
    $("dockModes").addEventListener("click", () => ($("modesModal").hidden = false));
    $("btnOpenSaved").addEventListener("click", openSavedGamesModal);
    $("btnOpenLeaderboard").addEventListener("click", openLeaderboardModal);
    $("dockSql").addEventListener("click", openSavedGamesModal);
    $("btnSavedToLeaderboard").addEventListener("click", () => {
      $("savedModal").hidden = true;
      openLeaderboardModal();
    });
    $("btnLeaderboardToSaved").addEventListener("click", () => {
      $("leaderboardModal").hidden = true;
      openSavedGamesModal();
    });

    $("dockMoves").addEventListener("click", () => $("sidebarPanel").classList.toggle("mobile-open"));
    $("btnCloseMoves").addEventListener("click", () => $("sidebarPanel").classList.remove("mobile-open"));

    $("themeSelect").addEventListener("change", (e) => {
      document.body.className = `theme-${e.target.value}`;
    });

    // Start PvP (With Friends)
    $("btnStartPvp").addEventListener("click", async () => {
      closeLanStream();
      const payload = await api("/api/games", "POST", {
        mode: "pvp",
        white_name: $("pvpWhiteName").value || "Player 1",
        black_name: $("pvpBlackName").value || "Player 2",
        tabletop_rotated: $("pvpTabletopRotate").checked,
      });
      $("modesModal").hidden = true;
      applyNewPayload(payload, { orientForUser: true });
    });

    // Start AI (500–1200 Elo)
    $("btnStartAi").addEventListener("click", async () => {
      closeLanStream();
      const payload = await api("/api/games", "POST", {
        mode: "ai",
        human_name: $("aiHumanName").value || "Player 1",
        ai_level: state.selectedAiLevel,
        human_color: $("aiHumanColor").value,
      });
      $("modesModal").hidden = true;
      applyNewPayload(payload, { orientForUser: true });
    });

    // Host LAN Room
    $("btnHostLan").addEventListener("click", async () => {
      const res = await api("/api/lan/host", "POST", {
        username: $("lanHostName").value || "Host",
        color: $("lanHostColor").value,
      });
      state.lan.code = res.room.code;
      state.lan.yourColor = res.your_color;
      const shareUrl = `http://${res.lan_ip}:${res.port}/?room=${res.room.code}`;
      $("lanWaitCode").textContent = res.room.code;
      $("lanShareUrl").textContent = shareUrl;
      $("lanWaitingBox").hidden = false;
      connectLanStream(res.room.code);
    });

    // Join LAN Room
    $("btnJoinLan").addEventListener("click", async () => {
      const code = $("lanJoinCode").value.trim().toUpperCase();
      if (!code) return;
      try {
        const res = await api("/api/lan/join", "POST", {
          code,
          username: $("lanGuestName").value || "Guest",
        });
        state.lan.code = res.room.code;
        state.lan.yourColor = res.your_color;
        connectLanStream(res.room.code);
        $("modesModal").hidden = true;
        applyNewPayload(res.state, { orientForUser: true });
      } catch (err) {
        $("statusBanner").textContent = err.message;
        alert(err.message);
      }
    });

    const copyText = (txt) => navigator.clipboard && navigator.clipboard.writeText(txt);
    $("btnCopyInvite").addEventListener("click", () => copyText($("lanShareUrl").textContent));
    $("btnCopyRoomUrl").addEventListener("click", () => {
      if (state.lan.code && state.bootstrap) {
        copyText(`http://${state.bootstrap.lan_ip}:${state.bootstrap.port}/?room=${state.lan.code}`);
      }
    });

    // Flip / Rotate toggle
    const flipAction = () => {
      if (!state.payload) return;
      if (state.payload.game.mode === "pvp") {
        // Keep board fixed; toggle 180° opponent piece rotation
        state.tabletopRotated = !state.tabletopRotated;
      } else {
        state.flipped = !state.flipped;
      }
      renderAll();
    };
    $("btnFlipOrRotate").addEventListener("click", flipAction);
    $("dockFlip").addEventListener("click", flipAction);

    // Undo
    const undoAction = async () => {
      if (!state.payload || state.replay.active) return;
      const res = await api(`/api/games/${state.payload.game.id}/undo`, "POST", {});
      applyNewPayload(res);
    };
    $("btnUndo").addEventListener("click", undoAction);
    $("dockUndo").addEventListener("click", undoAction);

    // Resign
    $("btnResign").addEventListener("click", async () => {
      if (!state.payload || state.payload.game.status !== "in_progress") return;
      const g = state.payload.game;
      const side = g.mode === "lan"
        ? state.lan.yourColor
        : g.mode === "ai"
          ? (g.white_is_bot ? "b" : "w")
          : state.payload.turn;
      if (g.mode === "lan") {
        const res = await api("/api/lan/action", "POST", { code: state.lan.code, action: "resign", side });
        applyNewPayload(res.state);
      } else {
        const res = await api(`/api/games/${g.id}/resign`, "POST", { side });
        applyNewPayload(res);
      }
    });

    // Draw
    $("btnDraw").addEventListener("click", async () => {
      if (!state.payload || state.payload.game.status !== "in_progress") return;
      const g = state.payload.game;
      if (g.mode === "lan") {
        await api("/api/lan/action", "POST", {
          code: state.lan.code,
          action: "draw_offer",
          side: state.lan.yourColor,
        });
        $("statusBanner").textContent = "Draw offer sent to opponent.";
      } else {
        const res = await api(`/api/games/${g.id}/draw`, "POST", {});
        applyNewPayload(res);
      }
    });

    $("btnAcceptDraw").addEventListener("click", async () => {
      const res = await api("/api/lan/action", "POST", {
        code: state.lan.code,
        action: "draw_accept",
        side: state.lan.yourColor,
      });
      $("drawOfferBar").hidden = true;
      applyNewPayload(res.state);
    });

    $("btnDeclineDraw").addEventListener("click", async () => {
      await api("/api/lan/action", "POST", {
        code: state.lan.code,
        action: "draw_decline",
        side: state.lan.yourColor,
      });
      $("drawOfferBar").hidden = true;
    });

    // Replay scrubber
    $("btnRepStart").addEventListener("click", () => { state.replay.index = 0; renderAll(); });
    $("btnRepPrev").addEventListener("click", () => { state.replay.index = Math.max(0, state.replay.index - 1); renderAll(); });
    $("btnRepNext").addEventListener("click", () => { state.replay.index = Math.min(state.payload.moves.length, state.replay.index + 1); renderAll(); });
    $("btnRepEnd").addEventListener("click", () => { state.replay.index = state.payload.moves.length; renderAll(); });
    $("btnRepExit").addEventListener("click", () => { state.replay.active = false; renderAll(); });
  }

  async function init() {
    setupBoardPointerEvents();
    wireControls();
    state.bootstrap = await api("/api/bootstrap");
    renderAiLevelCards(state.bootstrap.ai_levels);

    const params = new URLSearchParams(window.location.search);
    const roomParam = params.get("room");
    if (roomParam) {
      // Open LAN tab with pre-filled room code for instant mobile join
      $("modesModal").hidden = false;
      document.querySelector('[data-tab="lan"]').click();
      $("lanJoinCode").value = roomParam.toUpperCase();
    }

    // Start an initial With Friends tabletop board right away
    const initial = await api("/api/games", "POST", {
      mode: "pvp",
      white_name: "Player 1",
      black_name: "Player 2",
      tabletop_rotated: true,
    });
    applyNewPayload(initial, { orientForUser: true });
  }

  init().catch((err) => {
    $("statusBanner").textContent = `Init error: ${err.message}`;
  });
})();
