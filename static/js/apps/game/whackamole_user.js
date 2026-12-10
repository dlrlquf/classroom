registerUserApp('whackamole', (root) => {
    const scope = createSocketScope();
    const status = root.querySelector('#whackamole-user-status');
    const playerName = root.querySelector('#whackamole-player-name');
    const playerRole = root.querySelector('#whackamole-player-role');
    const playerPartner = root.querySelector('#whackamole-player-partner');
    const playerRound = root.querySelector('#whackamole-player-round');
    const playerScore = root.querySelector('#whackamole-player-score');
    const partnerScore = root.querySelector('#whackamole-partner-score');
    const playerResult = root.querySelector('#whackamole-player-result');
    const canvas = root.querySelector('#whackamole-board');
    const context = canvas.getContext('2d');
    const signalEvents = new Set(['mole_out', 'mole_in', 'swing']);
    const holes = [
        { x: 140, y: 90 },
        { x: 380, y: 90 },
        { x: 620, y: 90 },
        { x: 80, y: 220 },
        { x: 280, y: 220 },
        { x: 480, y: 220 },
        { x: 680, y: 220 },
        { x: 140, y: 350 },
        { x: 380, y: 350 },
        { x: 620, y: 350 },
    ];
    const originalSocketEmit = socket.emit;
    let stunnedUntil = 0;
    let stunTimer = null;
    let statusMessage = '호스트가 게임을 시작하기를 기다리는 중입니다.';
    let currentState = { phase: 'waiting' };
    let phase = 'waiting';
    let role = null;
    let moleVisible = false;
    let moleHoleIndex = null;
    let moleTransition = null;
    let moleStunUntil = 0;
    let moleStunTimer = null;
    let hammerStunUntil = 0;
    let hammerStunTimer = null;
    let hammerStunHoleIndex = null;
    let animationFrame = null;
    let clockTimer = null;
    let roundRemainingMsAtSync = 0;
    let roundClockSyncedAt = null;
    let roundDurationSeconds = 30;
    let roleAnnouncement = '';
    let roleAnnouncementUntil = 0;
    let activePointerId = null;
    let activeMoleHole = null;

    function setStatus(message) {
        statusMessage = message;
        updateStatus();
    }

    function renderScores(state) {
        playerScore.textContent = `${formatScore(state.score)}점`;
        partnerScore.textContent = `${formatScore(state.partner_score)}점`;
        playerResult.textContent = state.winner || state.room_winner || '-';
    }

    function formatScore(score) {
        const value = Number(score || 0);
        return Number.isFinite(value) ? value.toFixed(2) : '0.00';
    }

    function updateStatus() {
        status.textContent = performance.now() < stunnedUntil
            ? '기절 중 · 게임 신호를 보낼 수 없습니다.'
            : statusMessage;
    }

    function applyStun(durationMs) {
        const duration = Number.isFinite(durationMs) && durationMs > 0
            ? durationMs
            : 1000;
        stunnedUntil = Math.max(stunnedUntil, performance.now() + duration);
        updateStatus();
        if (stunTimer !== null) window.clearTimeout(stunTimer);
        stunTimer = window.setTimeout(() => {
            stunTimer = null;
            if (performance.now() < stunnedUntil) {
                applyStun(stunnedUntil - performance.now());
                return;
            }
            stunnedUntil = 0;
            updateStatus();
        }, Math.max(0, stunnedUntil - performance.now()));
    }

    const guardedSocketEmit = function (event, ...args) {
        if (signalEvents.has(event) && performance.now() < stunnedUntil) {
            const callback = args[args.length - 1];
            if (typeof callback === 'function') {
                callback({
                    ok: false,
                    message: '기절 상태에서는 게임 신호를 보낼 수 없습니다.',
                });
            }
            return socket;
        }
        return originalSocketEmit.apply(this, [event, ...args]);
    };
    socket.emit = guardedSocketEmit;

    function clearMoleStun() {
        moleStunUntil = 0;
        if (moleStunTimer !== null) window.clearTimeout(moleStunTimer);
        moleStunTimer = null;
    }

    function showMoleStun(durationMs) {
        const duration = Number.isFinite(durationMs) && durationMs > 0
            ? durationMs
            : 1000;
        moleStunUntil = performance.now() + duration;
        if (moleStunTimer !== null) window.clearTimeout(moleStunTimer);
        moleStunTimer = window.setTimeout(() => {
            moleStunTimer = null;
            moleStunUntil = 0;
            requestDraw();
        }, duration);
        requestDraw();
    }

    function clearHammerStun() {
        hammerStunUntil = 0;
        hammerStunHoleIndex = null;
        if (hammerStunTimer !== null) window.clearTimeout(hammerStunTimer);
        hammerStunTimer = null;
    }

    function showHammerStun(holeIndex, durationMs) {
        const duration = Number.isFinite(durationMs) && durationMs > 0
            ? durationMs
            : 1000;
        hammerStunHoleIndex = holeIndex;
        hammerStunUntil = performance.now() + duration;
        if (hammerStunTimer !== null) window.clearTimeout(hammerStunTimer);
        hammerStunTimer = window.setTimeout(() => {
            hammerStunTimer = null;
            hammerStunUntil = 0;
            hammerStunHoleIndex = null;
            requestDraw();
        }, duration);
        requestDraw();
    }

    function requestDraw() {
        if (animationFrame === null) {
            animationFrame = window.requestAnimationFrame(drawBoard);
        }
    }

    function showRoleAnnouncement(nextRole) {
        roleAnnouncement = nextRole === 'hammer'
            ? '당신은 망치입니다.'
            : '당신은 두더지입니다.';
        roleAnnouncementUntil = performance.now() + 2500;
        requestDraw();
    }

    function drawRoundClock() {
        if (phase !== 'playing' || roundClockSyncedAt === null) return;
        const remainingMs = Math.max(
            0,
            roundRemainingMsAtSync
                - (performance.now() - roundClockSyncedAt)
        );
        const totalMs = Math.max(1, roundDurationSeconds * 1000);
        const elapsedRatio = 1 - Math.min(1, remainingMs / totalMs);
        const centerX = canvas.width / 2;
        const centerY = 32;
        const radius = 23;
        const remainingSeconds = Math.ceil(remainingMs / 1000);
        const minutes = Math.floor(remainingSeconds / 60);
        const seconds = remainingSeconds % 60;
        const clockText = `${String(minutes).padStart(2, '0')}:`
            + `${String(seconds).padStart(2, '0')}`;

        context.save();
        context.fillStyle = 'rgba(255, 255, 255, 0.94)';
        context.beginPath();
        context.arc(centerX, centerY, radius, 0, Math.PI * 2);
        context.fill();
        context.strokeStyle = '#493a2d';
        context.lineWidth = 2;
        context.stroke();
        context.beginPath();
        context.arc(
            centerX,
            centerY,
            radius - 3,
            -Math.PI / 2,
            -Math.PI / 2 + elapsedRatio * Math.PI * 2
        );
        context.strokeStyle = '#db5548';
        context.lineWidth = 3;
        context.stroke();
        context.fillStyle = '#2d241d';
        context.font = 'bold 12px sans-serif';
        context.textAlign = 'center';
        context.textBaseline = 'middle';
        context.fillText(clockText, centerX, centerY);
        context.restore();
    }

    function drawRoleAnnouncement(now) {
        if (!roleAnnouncement || now >= roleAnnouncementUntil) return;
        const width = 270;
        const height = 42;
        const x = (canvas.width - width) / 2;
        const y = (canvas.height - height) / 2;
        context.save();
        context.fillStyle = 'rgba(35, 44, 32, 0.88)';
        context.fillRect(x, y, width, height);
        context.fillStyle = '#fff';
        context.font = 'bold 18px sans-serif';
        context.textAlign = 'center';
        context.textBaseline = 'middle';
        context.fillText(roleAnnouncement, canvas.width / 2, canvas.height / 2);
        context.restore();
    }

    function drawScorePanels() {
        context.save();
        context.font = 'bold 15px sans-serif';
        context.textBaseline = 'middle';
        context.fillStyle = 'rgba(35, 44, 32, 0.88)';
        context.fillRect(12, 12, 230, 40);
        context.fillRect(canvas.width - 242, 12, 230, 40);
        context.fillStyle = '#fff';
        context.textAlign = 'left';
        context.fillText(
            `내 점수  ${formatScore(currentState.score)}점`,
            24,
            32
        );
        context.textAlign = 'right';
        context.fillText(
            `상대 점수  ${formatScore(currentState.partner_score)}점`,
            canvas.width - 24,
            32
        );
        context.restore();
    }

    function drawHole(hole, index) {
        context.fillStyle = '#72502f';
        context.beginPath();
        context.ellipse(hole.x, hole.y + 5, 65, 34, 0, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#30241b';
        context.beginPath();
        context.ellipse(hole.x, hole.y, 58, 27, 0, 0, Math.PI * 2);
        context.fill();
        context.strokeStyle = '#a87a45';
        context.lineWidth = 5;
        context.beginPath();
        context.ellipse(hole.x, hole.y, 62, 30, 0, 0, Math.PI * 2);
        context.stroke();
        context.fillStyle = '#3e2d20';
        context.beginPath();
        context.arc(hole.x, hole.y + 48, 14, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#fff4d6';
        context.font = 'bold 15px sans-serif';
        context.textAlign = 'center';
        context.textBaseline = 'middle';
        context.fillText(String(index + 1), hole.x, hole.y + 48);
    }

    function drawMole(hole, progress, stunned) {
        const lift = 42 * progress;
        const centerY = hole.y + 18 - lift;
        context.save();
        context.fillStyle = '#87532f';
        context.beginPath();
        context.arc(hole.x - 19, centerY - 20, 13, 0, Math.PI * 2);
        context.arc(hole.x + 19, centerY - 20, 13, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#d7a47a';
        context.beginPath();
        context.arc(hole.x - 19, centerY - 20, 6, 0, Math.PI * 2);
        context.arc(hole.x + 19, centerY - 20, 6, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#a86d42';
        context.beginPath();
        context.ellipse(hole.x, centerY, 34, 31, 0, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#fff';
        context.beginPath();
        context.arc(hole.x - 12, centerY - 5, 6, 0, Math.PI * 2);
        context.arc(hole.x + 12, centerY - 5, 6, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#222';
        context.beginPath();
        context.arc(hole.x - 12, centerY - 5, 2.5, 0, Math.PI * 2);
        context.arc(hole.x + 12, centerY - 5, 2.5, 0, Math.PI * 2);
        context.fill();
        context.fillStyle = '#e88b83';
        context.beginPath();
        context.ellipse(hole.x, centerY + 9, 7, 5, 0, 0, Math.PI * 2);
        context.fill();
        if (stunned) {
            context.fillStyle = '#f4c542';
            context.font = 'bold 16px sans-serif';
            context.fillText('기절!', hole.x, centerY - 43);
        }
        context.restore();
    }

    function drawStunnedHammer(hole) {
        context.save();
        context.translate(hole.x + 28, hole.y - 20);
        context.rotate(1.15);
        context.fillStyle = '#744629';
        context.fillRect(-5, -2, 10, 48);
        context.fillStyle = '#697786';
        context.fillRect(-22, -13, 44, 18);
        context.restore();
        context.fillStyle = '#f4c542';
        context.font = 'bold 16px sans-serif';
        context.fillText('기절!', hole.x + 36, hole.y - 44);
    }

    function drawBoard() {
        animationFrame = null;
        const now = performance.now();
        context.clearRect(0, 0, canvas.width, canvas.height);
        context.fillStyle = '#d9efb5';
        context.fillRect(0, 0, canvas.width, canvas.height);

        holes.forEach(drawHole);

        let animating = false;
        if (moleTransition && moleHoleIndex !== null) {
            const progress = Math.min(
                1,
                (now - moleTransition.startedAt) / 240
            );
            drawMole(
                holes[moleHoleIndex],
                progress,
                now < moleStunUntil
            );
            if (progress < 1) {
                animating = true;
            } else {
                moleTransition = null;
            }
        } else if (moleVisible && moleHoleIndex !== null) {
            drawMole(holes[moleHoleIndex], 1, now < moleStunUntil);
        }

        if (
            hammerStunHoleIndex !== null
            && now < hammerStunUntil
        ) {
            drawStunnedHammer(holes[hammerStunHoleIndex]);
        }

        drawRoleAnnouncement(now);
        drawScorePanels();
        drawRoundClock();

        if (animating) requestDraw();
    }

    function startMoleTransition(type, holeIndex) {
        if (type === 'in') {
            moleVisible = false;
            moleHoleIndex = null;
            moleTransition = null;
            clearMoleStun();
            requestDraw();
            return;
        }
        clearMoleStun();
        moleHoleIndex = holeIndex;
        moleVisible = true;
        moleTransition = { startedAt: performance.now() };
        requestDraw();
    }

    function findHole(event) {
        const rect = canvas.getBoundingClientRect();
        const x = (event.clientX - rect.left) * canvas.width / rect.width;
        const y = (event.clientY - rect.top) * canvas.height / rect.height;
        return holes.findIndex((hole) => {
            const dx = (x - hole.x) / 65;
            const dy = (y - hole.y) / 34;
            return dx * dx + dy * dy <= 1;
        });
    }

    function sendSignal(event, holeIndex) {
        socket.emit(event, { hole_index: holeIndex }, (response) => {
            if (!response || !response.ok) {
                setStatus((response && response.message)
                    || '신호를 전달하지 못했습니다.');
            }
        });
    }

    function onPointerDown(event) {
        if (
            phase !== 'playing'
            || !['mole', 'hammer'].includes(role)
            || performance.now() < stunnedUntil
            || activePointerId !== null
            || (role === 'mole' && moleVisible)
        ) {
            return;
        }
        const holeIndex = findHole(event);
        if (holeIndex < 0) return;

        event.preventDefault();
        activePointerId = event.pointerId;
        canvas.setPointerCapture(event.pointerId);
        if (role === 'mole') {
            activeMoleHole = holeIndex;
            sendSignal('mole_out', holeIndex);
        } else {
            sendSignal('swing', holeIndex);
        }
    }

    function onPointerUp(event) {
        if (event.pointerId !== activePointerId) return;
        activePointerId = null;
        const holeIndex = activeMoleHole;
        activeMoleHole = null;
        if (role === 'mole' && holeIndex !== null && phase === 'playing') {
            sendSignal('mole_in', holeIndex);
        }
    }

    function renderState(state) {
        currentState = { ...currentState, ...state };
        renderScores(currentState);
        phase = state.phase;
        role = state.role || null;
        canvas.hidden = phase !== 'playing';
        roundDurationSeconds = state.round_duration_seconds
            || roundDurationSeconds;
        if (Number.isFinite(state.round_remaining_ms)) {
            roundRemainingMsAtSync = Math.max(0, state.round_remaining_ms);
            roundClockSyncedAt = performance.now();
        }
        if (phase === 'playing' && clockTimer === null) {
            clockTimer = window.setInterval(requestDraw, 200);
        } else if (phase !== 'playing' && clockTimer !== null) {
            window.clearInterval(clockTimer);
            clockTimer = null;
        }
        const roomState = state.room_state;
        moleVisible = Boolean(roomState && roomState.mole_visible);
        moleHoleIndex = roomState && Number.isInteger(roomState.mole_hole_index)
            ? roomState.mole_hole_index
            : null;
        moleTransition = null;
        clearMoleStun();
        clearHammerStun();
        if (roomState && roomState.mole_stun_remaining_ms > 0) {
            showMoleStun(roomState.mole_stun_remaining_ms);
        }
        if (
            roomState
            && roomState.last_swing === 'miss'
            && roomState.hammer_stun_remaining_ms > 0
            && Number.isInteger(roomState.last_hole_index)
        ) {
            showHammerStun(
                roomState.last_hole_index,
                roomState.hammer_stun_remaining_ms
            );
        }

        playerName.textContent = state.name || playerName.textContent || '-';
        if (role === 'mole') playerRole.textContent = '두더지';
        else if (role === 'hammer') playerRole.textContent = '망치';
        else if (state.bye) playerRole.textContent = '부전승';
        else if (state.eliminated) playerRole.textContent = '탈락';
        else if (state.waiting_for_partner) {
            playerRole.textContent = '짝 대기 중';
        } else {
            playerRole.textContent = '대기 중';
        }
        playerPartner.textContent = state.partner
            ? state.partner.name
            : '-';
        if (state.round_number) {
            const progress = state.competition_mode === 'tournament'
                ? `${state.tournament_round_number}/`
                    + `${state.tournament_total_rounds}대회전`
                : `${state.competition_game_number}/`
                    + `${state.competition_game_count}게임`;
            playerRound.textContent = `${progress} · `
                + `${state.round_number}/${state.total_rounds}라운드`;
        } else {
            playerRound.textContent = '-';
        }

        if (state.phase === 'playing' && state.bye) {
            setStatus('이번 대진은 부전승입니다.');
        } else if (state.phase === 'playing' && state.eliminated) {
            setStatus('토너먼트에서 탈락했습니다.');
        } else if (state.phase === 'playing' && state.waiting_for_partner) {
            setStatus('짝을 기다리는 중');
        } else if (state.phase === 'starting' && role === 'mole') {
            setStatus('다음 라운드 준비 중 · 당신은 두더지입니다.');
        } else if (state.phase === 'starting' && role === 'hammer') {
            setStatus('다음 라운드 준비 중 · 당신은 망치입니다.');
        } else if (state.phase === 'starting' && state.bye) {
            setStatus('다음 라운드 준비 중 · 이번 대진은 부전승입니다.');
        } else if (state.phase === 'starting' && state.eliminated) {
            setStatus('토너먼트에서 탈락했습니다.');
        } else if (state.phase === 'starting') {
            setStatus('다음 라운드를 준비하고 있습니다.');
        } else if (state.phase === 'playing') {
            setStatus('게임 진행 중');
        } else if (state.phase === 'ended') {
            setStatus(state.winner
                ? `게임 종료 · 최종 승자: ${state.winner}`
                : '게임 종료');
        } else {
            setStatus('게임 시작 대기 중');
        }
        if (state.stun_remaining_ms > 0) applyStun(state.stun_remaining_ms);
        requestDraw();
    }

    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
    canvas.addEventListener('lostpointercapture', onPointerUp);

    const handleGameStart = (state) => {
        renderState(state);
        if (state.role) showRoleAnnouncement(state.role);
    };
    scope.on('whackamole_started', handleGameStart);
    scope.on('whackamole_role_announcement', renderState);
    scope.on('whackamole_round_started', renderState);
    scope.on('whackamole_ended', (data) => {
        renderState({ ...currentState, ...data, phase: 'ended' });
    });
    scope.on('whackamole_stunned', (data) => {
        applyStun(data && data.duration_ms);
    });
    scope.on('whackamole_score', (data) => {
        currentState = { ...currentState, ...data };
        renderScores(currentState);
        if (Number.isFinite(data.round_remaining_ms)) {
            roundRemainingMsAtSync = Math.max(0, data.round_remaining_ms);
            roundClockSyncedAt = performance.now();
            requestDraw();
        }
    });
    scope.on('mole_out', (data) => {
        startMoleTransition('out', data.hole_index);
    });
    scope.on('mole_in', (data) => {
        startMoleTransition('in', data.hole_index);
    });
    scope.on('swing_result', (data) => {
        if (data.hit) {
            clearHammerStun();
            moleVisible = true;
            moleHoleIndex = data.hole_index;
            moleTransition = null;
            showMoleStun(data.stun_duration_ms);
        } else {
            showHammerStun(data.hole_index, data.stun_duration_ms);
        }
        requestDraw();
    });
    scope.on('connect', () => {
        socket.emit('whackamole_sync', (response) => {
            if (response && response.ok) renderState(response);
            else setStatus((response && response.message)
                || '게임 상태를 불러오지 못했습니다.');
        });
    });
    socket.emit('whackamole_sync', (response) => {
        if (response && response.ok) renderState(response);
        else setStatus((response && response.message)
            || '게임 상태를 불러오지 못했습니다.');
    });
    requestDraw();

    return () => {
        scope.dispose();
        if (stunTimer !== null) window.clearTimeout(stunTimer);
        if (moleStunTimer !== null) window.clearTimeout(moleStunTimer);
        if (hammerStunTimer !== null) window.clearTimeout(hammerStunTimer);
        if (clockTimer !== null) window.clearInterval(clockTimer);
        if (animationFrame !== null) window.cancelAnimationFrame(animationFrame);
        if (socket.emit === guardedSocketEmit) socket.emit = originalSocketEmit;
    };
});
