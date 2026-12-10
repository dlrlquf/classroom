registerUserApp('landflip', (root) => {
    const scope = createSocketScope();
<<<<<<< HEAD:static/js/apps/game/landflip_user.js
    const status = root.querySelector('#landflip-user-status');
    const teamChoice = root.querySelector('#landflip-team-choice');
    const teamOptions = root.querySelector('#landflip-team-options');
    const myTeamSection = root.querySelector('#landflip-my-team');
    const myTeamName = root.querySelector('#landflip-my-team-name');
    const myTeamMembers = root.querySelector('#landflip-my-team-members');
    const boardSection = root.querySelector('#landflip-user-board-section');
    const boardStatus = root.querySelector('#landflip-board-status');
    const roundTimer = root.querySelector('#landflip-user-round-timer');
    const scoreboard = root.querySelector('#landflip-user-scoreboard');
    const board = root.querySelector('#landflip-user-board');
    const map = createLandflipMapRenderer(board, claimTile);
=======
    const status = root.querySelector('#landfliip-user-status');
    const teamChoice = root.querySelector('#landfliip-team-choice');
    const teamOptions = root.querySelector('#landfliip-team-options');
    const myTeamSection = root.querySelector('#landfliip-my-team');
    const myTeamName = root.querySelector('#landfliip-my-team-name');
    const myTeamMembers = root.querySelector('#landfliip-my-team-members');
    const boardSection = root.querySelector('#landfliip-user-board-section');
    const boardStatus = root.querySelector('#landfliip-board-status');
    const remainingTime = root.querySelector('#landfliip-remaining-time');
    const scoreboard = root.querySelector('#landfliip-user-scoreboard');
    const board = root.querySelector('#landfliip-user-board');
    const map = createLandfliipMapRenderer(board, claimTile);
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_user.js

    let state = null;
    let renderedMapSize = null;
    let cooldownUntil = 0;
    let cooldownTimer = null;
<<<<<<< HEAD:static/js/apps/game/landflip_user.js
    let roundTimerId = null;
=======
    let remainingTimer = null;
    let remainingUntil = null;
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_user.js
    let lastActionMessage = '';
    const tileNeighbors = [[1, 0], [0, 1], [-1, 1], [-1, 0], [0, -1], [1, -1]];

    function renderRoundTimer() {
        if (!state || state.phase !== 'running' || !Number.isFinite(state.ends_at)) {
            roundTimer.textContent = '';
            if (roundTimerId) window.clearInterval(roundTimerId);
            roundTimerId = null;
            return;
        }
        const remaining = Math.max(0, Math.ceil((state.ends_at - Date.now()) / 1000));
        const minutes = Math.floor(remaining / 60);
        const seconds = String(remaining % 60).padStart(2, '0');
        roundTimer.textContent = `남은 시간 ${minutes}:${seconds}`;
        if (!roundTimerId) {
            roundTimerId = window.setInterval(renderRoundTimer, 250);
        }
    }

    function colorsByTeam() {
        return new Map((state ? state.teams : []).map((team) => [team.id, team.color]));
    }

    function updateTeamBackground(team) {
        if (!team || !team.color) {
            document.body.classList.remove('landfliip-team-background');
            document.body.style.removeProperty('--landfliip-team-color');
            return;
        }
        document.body.style.setProperty('--landfliip-team-color', team.color);
        document.body.classList.add('landfliip-team-background');
    }

    function renderRemainingTime() {
        const remainingSeconds = Math.ceil(
            Math.max(0, remainingUntil - Date.now()) / 1000
        );
        const minutes = Math.floor(remainingSeconds / 60);
        const seconds = String(remainingSeconds % 60).padStart(2, '0');
        remainingTime.textContent = `남은 시간 ${minutes}:${seconds}`;
    }

    function syncRemainingTime() {
        if (state.phase !== 'running' || !Number.isFinite(state.remaining_ms)) {
            if (remainingTimer) window.clearInterval(remainingTimer);
            remainingTimer = null;
            remainingUntil = null;
            remainingTime.hidden = true;
            return;
        }
        remainingUntil = Date.now() + state.remaining_ms;
        remainingTime.hidden = false;
        renderRemainingTime();
        if (!remainingTimer) {
            remainingTimer = window.setInterval(renderRemainingTime, 250);
        }
    }

    function renderScoreboard() {
        if (!state) return;
        const counts = map.getCounts();
        scoreboard.replaceChildren();
        state.teams.forEach((team) => {
            const row = document.createElement('li');
            const dot = document.createElement('span');
            dot.className = 'landflip-team-dot';
            dot.style.backgroundColor = team.color;
            const label = document.createElement('span');
            label.textContent = `${team.name}: ${counts.get(team.id) || 0}칸`;
            row.append(dot, label);
            scoreboard.appendChild(row);
        });
    }

    function renderTeamChoice() {
        teamOptions.replaceChildren();
        const canChoose = state && state.phase === 'setup'
            && state.configured && state.mode === 'participant';
        teamChoice.hidden = !canChoose;
        if (!canChoose) return;

        state.teams.forEach((team) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.style.setProperty('--team-color', team.color);
            button.textContent = `${team.name} (${team.member_count}명)`;
            const isCurrentTeam = state.team && state.team.id === team.id;
            button.setAttribute('aria-pressed', String(Boolean(isCurrentTeam)));
            button.addEventListener('click', () => {
                status.textContent = '팀을 선택하고 있습니다...';
                socket.emit('landflip_team_choose', { team_id: team.id }, (response) => {
                    if (!response || !response.ok) {
                        status.textContent = response && response.message
                            ? response.message
                            : '팀을 선택하지 못했습니다.';
                        return;
                    }
                    renderState(response);
                });
            });
            teamOptions.appendChild(button);
        });
    }

    function renderMyTeam() {
        const team = state && state.team;
        myTeamSection.hidden = !team;
        if (!team) return;
        myTeamSection.style.setProperty('--team-color', team.color);
        myTeamName.textContent = team.name;
        myTeamMembers.replaceChildren();
        team.members.forEach((member) => {
            const item = document.createElement('li');
            item.textContent = member.name;
            myTeamMembers.appendChild(item);
        });
    }

    function renderBoard(forceRefresh) {
        const isActive = state
            && (state.phase === 'running' || state.phase === 'finished');
        boardSection.hidden = !isActive;
        if (!isActive) {
            map.clear();
            renderedMapSize = null;
            return;
        }
        if (forceRefresh || renderedMapSize !== state.map_size) {
            map.create(state.map_size);
            map.applySnapshot(state.claimed_tiles || [], colorsByTeam());
            renderedMapSize = state.map_size;
        }
        renderScoreboard();
        if (state.phase === 'finished') {
            boardStatus.textContent = '게임이 종료되었습니다. 팀별 점유 타일 수를 확인하세요.';
        } else if (!state.team) {
            boardStatus.textContent = '게임에 참가할 팀이 지정되지 않았습니다.';
        } else {
            boardStatus.textContent = lastActionMessage
                || '첫 타일은 자유롭게 선택할 수 있고, 이후에는 자기 팀 타일과 인접한 곳만 선택할 수 있습니다.';
        }
    }

    function renderState(nextState, forceMapRefresh) {
        if (!nextState || !nextState.ok) {
            if (nextState && nextState.message) status.textContent = nextState.message;
            return;
        }
        state = nextState;
        updateTeamBackground(state.team);
        syncRemainingTime();
        renderTeamChoice();
        renderMyTeam();
        renderBoard(forceMapRefresh);
        renderRoundTimer();

        if (!state.configured) {
            status.textContent = '호스트가 팀을 설정하고 있습니다.';
        } else if (state.phase === 'running') {
            status.textContent = state.team
                ? `게임 진행 중 · ${state.team.name}`
                : '게임이 시작되었습니다.';
        } else if (state.phase === 'finished') {
            status.textContent = '게임이 종료되었습니다.';
        } else if (state.mode === 'participant' && !state.team) {
            status.textContent = '참가할 팀을 선택해 주세요.';
        } else if (!state.team) {
            status.textContent = '호스트가 팀을 배정할 때까지 기다려 주세요.';
        } else {
            status.textContent = `${state.team.name}에 배정되었습니다. 호스트가 게임을 시작하면 지도를 선택할 수 있습니다.`;
        }
    }

    function syncState() {
        socket.emit('landflip_sync', (response) => {
            if (response && response.ok) renderState(response, true);
            else if (response && response.message) status.textContent = response.message;
        });
    }

    function updateCooldown() {
        const remaining = cooldownUntil - Date.now();
        if (remaining <= 0) {
            if (cooldownTimer) window.clearInterval(cooldownTimer);
            cooldownTimer = null;
            lastActionMessage = '';
            if (state && state.phase === 'running') {
                boardStatus.textContent = '다시 타일을 선택할 수 있습니다.';
            }
            return;
        }
        boardStatus.textContent = `다음 타일 선택까지 ${(remaining / 1000).toFixed(1)}초`;
    }

    function claimTile(q, r) {
        if (!state || state.phase !== 'running' || !state.team) return;
        if (Date.now() < cooldownUntil) return;

        const mapSize = window.LANDFLIIP_MAP_SIZES[state.map_size];
        const axialQ = mapSize ? q - mapSize.radius : 0;
        const axialR = mapSize ? r - mapSize.radius : 0;
        if (
            !mapSize
            || Math.max(
                Math.abs(axialQ),
                Math.abs(axialR),
                Math.abs(axialQ + axialR)
            ) > mapSize.radius
        ) {
            lastActionMessage = '지도 밖의 타일입니다.';
            boardStatus.textContent = lastActionMessage;
            return;
        }

        const teamId = state.team.id;
        const claimedTiles = new Map(
            (state.claimed_tiles || []).map(([claimedQ, claimedR, claimedTeamId]) => [
                `${claimedQ},${claimedR}`,
                claimedTeamId,
            ])
        );
        if (claimedTiles.get(`${q},${r}`) === teamId) {
            lastActionMessage = '이미 우리 팀이 차지한 타일입니다.';
            boardStatus.textContent = lastActionMessage;
            return;
        }
        if (
            state.has_selected_first_tile
            && !tileNeighbors.some(([dq, dr]) => (
                claimedTiles.get(`${q + dq},${r + dr}`) === teamId
            ))
        ) {
            lastActionMessage = '우리 팀 타일과 인접한 곳만 선택할 수 있습니다.';
            boardStatus.textContent = lastActionMessage;
            return;
        }

        cooldownUntil = Date.now() + 1000;
        lastActionMessage = '';
        const hadSelectedFirstTile = state.has_selected_first_tile;
        state.has_selected_first_tile = true;
        updateCooldown();
        if (!cooldownTimer) {
            cooldownTimer = window.setInterval(updateCooldown, 100);
        }
        socket.emit('landflip_tile_claim', { q, r }, (response) => {
            if (response && response.ok) {
                lastActionMessage = '타일을 차지했습니다.';
                if (Date.now() >= cooldownUntil) boardStatus.textContent = lastActionMessage;
                return;
            }
            state.has_selected_first_tile = hadSelectedFirstTile;
            lastActionMessage = response && response.message
                ? response.message
                : '타일을 차지하지 못했습니다.';
            if (response && response.retry_after_ms) {
                cooldownUntil = Math.max(
                    cooldownUntil,
                    Date.now() + response.retry_after_ms
                );
            }
            if (Date.now() >= cooldownUntil) boardStatus.textContent = lastActionMessage;
        });
    }

    scope.on('landflip_user_state', renderState);
    scope.on('landflip_team_state', (teamState) => {
        if (!state || !teamState) return;
        renderState({
            ok: true,
            ...state,
            ...teamState,
            team: state.team,
            claimed_tiles: state.claimed_tiles,
        });
    });
    scope.on('landflip_game_state', (gameState) => {
        if (!state || !gameState) return;
        const claimedTiles = gameState.phase === 'running'
            ? []
            : state.claimed_tiles;
        renderState({ ok: true, ...state, ...gameState, claimed_tiles: claimedTiles });
    });
    scope.on('landflip_tile_changed', (change) => {
        if (!state || !change) return;
        const team = state.teams.find((item) => item.id === change.team_id);
        if (!team) return;
        map.applyChange(change.q, change.r, change.team_id, team.color);
        state.claimed_tiles = (state.claimed_tiles || [])
            .filter(([q, r]) => q !== change.q || r !== change.r)
            .concat([[change.q, change.r, change.team_id]]);
        renderScoreboard();
    });
    scope.on('connect', syncState);
    syncState();

    return () => {
        scope.dispose();
        updateTeamBackground(null);
        if (cooldownTimer) window.clearInterval(cooldownTimer);
<<<<<<< HEAD:static/js/apps/game/landflip_user.js
        if (roundTimerId) window.clearInterval(roundTimerId);
=======
        if (remainingTimer) window.clearInterval(remainingTimer);
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_user.js
    };
});
