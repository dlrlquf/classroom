<<<<<<< HEAD:static/js/apps/game/landflip_host.js
const modeSelect = document.querySelector('#landflip-team-mode');
const teamCountLabel = document.querySelector('#landflip-team-count-label');
const teamCountSelect = document.querySelector('#landflip-team-count');
const mapSizeSelect = document.querySelector('#landflip-map-size');
const roundDurationSelect = document.querySelector('#landflip-round-duration');
const configureButton = document.querySelector('#landflip-team-configure');
const randomizeButton = document.querySelector('#landflip-team-randomize');
const startButton = document.querySelector('#landflip-start');
const endButton = document.querySelector('#landflip-end');
const resetButton = document.querySelector('#landflip-reset');
const seatingHelp = document.querySelector('#landflip-seating-help');
const status = document.querySelector('#landflip-host-status');
const teamsContainer = document.querySelector('#landflip-host-teams');
const boardSection = document.querySelector('#landflip-board-section');
const roundTimer = document.querySelector('#landflip-round-timer');
const scoreboard = document.querySelector('#landflip-scoreboard');
const board = document.querySelector('#landflip-host-board');
const map = createLandflipMapRenderer(board);
=======
const modeSelect = document.querySelector('#landfliip-team-mode');
const teamCountLabel = document.querySelector('#landfliip-team-count-label');
const teamCountSelect = document.querySelector('#landfliip-team-count');
const mapSizeSelect = document.querySelector('#landfliip-map-size');
const durationSelect = document.querySelector('#landfliip-duration');
const configureButton = document.querySelector('#landfliip-team-configure');
const randomizeButton = document.querySelector('#landfliip-team-randomize');
const startButton = document.querySelector('#landfliip-start');
const endButton = document.querySelector('#landfliip-end');
const resetButton = document.querySelector('#landfliip-reset');
const seatingHelp = document.querySelector('#landfliip-seating-help');
const status = document.querySelector('#landfliip-host-status');
const teamsContainer = document.querySelector('#landfliip-host-teams');
const boardSection = document.querySelector('#landfliip-board-section');
const scoreboard = document.querySelector('#landfliip-scoreboard');
const board = document.querySelector('#landfliip-host-board');
const map = createLandfliipMapRenderer(board);
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_host.js

let state = null;
let renderedMapSize = null;
let roundTimerId = null;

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

function showResponse(response, fallback) {
    if (!response || !response.ok) {
        status.textContent = response && response.message
            ? response.message
            : fallback;
        return false;
    }
    if (response.phase === undefined) status.textContent = '설정이 반영되었습니다.';
    return true;
}

function emitAction(event, payload, fallback) {
    status.textContent = '처리 중입니다...';
    const acknowledge = (response) => {
        if (showResponse(response, fallback)) syncState();
    };
    if (payload === undefined) socket.emit(event, acknowledge);
    else socket.emit(event, payload, acknowledge);
}

function colorsByTeam() {
    return new Map((state ? state.teams : []).map((team) => [team.id, team.color]));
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

function createTeamCard(team) {
    const card = document.createElement('article');
    card.className = 'landflip-team-card';
    card.style.setProperty('--team-color', team.color);
    const heading = document.createElement('h3');
    heading.textContent = `${team.name} (${team.member_count}명)`;
    card.appendChild(heading);

    const memberList = document.createElement('ul');
    team.members.forEach((member) => {
        const row = document.createElement('li');
        const name = document.createElement('span');
        name.textContent = member.name;
        row.appendChild(name);
        if (state.phase === 'setup' && state.mode === 'seating') {
            const select = document.createElement('select');
            select.setAttribute('aria-label', `${member.name} 팀 배정`);
            state.teams.forEach((optionTeam) => {
                const option = document.createElement('option');
                option.value = String(optionTeam.id);
                option.textContent = optionTeam.name;
                option.selected = optionTeam.id === team.id;
                select.appendChild(option);
            });
            select.addEventListener('change', () => {
                emitAction('landflip_team_assign', {
                    client_id: member.id,
                    team_id: Number(select.value),
                }, '참가자를 다른 팀으로 옮기지 못했습니다.');
            });
            row.appendChild(select);
        }
        memberList.appendChild(row);
    });
    card.appendChild(memberList);
    return card;
}

function createUnassignedCard() {
    const card = document.createElement('article');
    card.className = 'landflip-team-card landflip-unassigned';
    const heading = document.createElement('h3');
    heading.textContent = `미배정 (${state.unassigned.length}명)`;
    card.appendChild(heading);
    const memberList = document.createElement('ul');
    state.unassigned.forEach((participant) => {
        const row = document.createElement('li');
        const name = document.createElement('span');
        name.textContent = participant.name;
        const select = document.createElement('select');
        select.setAttribute('aria-label', `${participant.name} 팀 배정`);
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = '팀 선택';
        placeholder.selected = true;
        select.appendChild(placeholder);
        state.teams.forEach((team) => {
            const option = document.createElement('option');
            option.value = String(team.id);
            option.textContent = team.name;
            select.appendChild(option);
        });
        select.addEventListener('change', () => {
            const teamId = Number(select.value);
            if (!teamId) return;
            emitAction('landflip_team_assign', {
                client_id: participant.id,
                team_id: teamId,
            }, '참가자를 팀에 배정하지 못했습니다.');
        });
        row.append(name, select);
        memberList.appendChild(row);
    });
    card.appendChild(memberList);
    return card;
}

function renderTeams() {
    teamsContainer.replaceChildren();
    if (!state) return;
    state.teams.forEach((team) => {
        teamsContainer.appendChild(createTeamCard(team));
    });
    if (state.phase === 'setup' && state.mode === 'seating'
        && state.unassigned.length) {
        teamsContainer.appendChild(createUnassignedCard());
    } else if (state.phase === 'setup' && state.mode === 'participant'
        && state.unassigned.length) {
        const card = document.createElement('article');
        card.className = 'landflip-team-card landflip-unassigned';
        const heading = document.createElement('h3');
        heading.textContent = `팀 선택 대기 (${state.unassigned.length}명)`;
        card.appendChild(heading);
        teamsContainer.appendChild(card);
    }
}

function renderBoard(forceRefresh) {
    if (!state || state.phase === 'setup') {
        boardSection.hidden = true;
        map.clear();
        renderedMapSize = null;
        return;
    }
    boardSection.hidden = false;
    if (forceRefresh || renderedMapSize !== state.map_size) {
        map.create(state.map_size);
        map.applySnapshot(state.claimed_tiles || [], colorsByTeam());
        renderedMapSize = state.map_size;
    }
    renderScoreboard();
}

function renderState(nextState, forceMapRefresh) {
    if (!nextState || !nextState.ok) {
        if (nextState && nextState.message) status.textContent = nextState.message;
        return;
    }
    state = nextState;
    const setup = state.phase === 'setup';
    if (!setup || !roundDurationSelect.dataset.initialized) {
        roundDurationSelect.value = String(state.round_duration_seconds);
        roundDurationSelect.dataset.initialized = 'true';
    }
    modeSelect.value = state.mode;
    teamCountSelect.value = String(Math.max(2, Math.min(8, state.team_count)));
    mapSizeSelect.value = state.map_size;
    durationSelect.value = String(state.duration_minutes);
    modeSelect.disabled = !setup;
    teamCountSelect.disabled = !setup;
    mapSizeSelect.disabled = !setup;
<<<<<<< HEAD:static/js/apps/game/landflip_host.js
    roundDurationSelect.disabled = !setup;
=======
    durationSelect.disabled = !setup;
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_host.js
    teamCountLabel.hidden = state.mode === 'seating';
    seatingHelp.hidden = !(setup && state.mode === 'seating');
    configureButton.hidden = !setup;
    configureButton.disabled = !setup;
    randomizeButton.hidden = !(setup && state.mode === 'random' && state.configured);
    startButton.hidden = !setup;
    startButton.disabled = !state.configured
        || state.unassigned.length > 0
        || state.teams.filter((team) => team.member_count > 0).length < 2;
    endButton.hidden = state.phase !== 'running';
    resetButton.hidden = state.phase !== 'finished';
    renderTeams();
    renderBoard(forceMapRefresh);
    renderRoundTimer();
    if (state.phase === 'running') {
        status.textContent = '게임 진행 중입니다.';
    } else if (state.phase === 'finished') {
        status.textContent = '게임이 종료되었습니다. 팀별 점유 타일 수를 확인하세요.';
    } else if (!state.configured) {
        status.textContent = '팀 분배 방식을 선택하고 팀 설정을 적용해 주세요.';
    } else if (state.unassigned.length) {
        status.textContent = `아직 ${state.unassigned.length}명을 배정해야 합니다.`;
    } else {
        status.textContent = '팀 설정이 완료되었습니다. 게임을 시작할 수 있습니다.';
    }
}

function syncState() {
    socket.emit('landflip_sync', (response) => {
        if (response && response.ok) renderState(response, true);
        else if (response && response.message) status.textContent = response.message;
    });
}

modeSelect.addEventListener('change', () => {
    teamCountLabel.hidden = modeSelect.value === 'seating';
    seatingHelp.hidden = modeSelect.value !== 'seating';
});

configureButton.addEventListener('click', () => {
    const payload = { mode: modeSelect.value };
    if (modeSelect.value !== 'seating') {
        payload.team_count = Number(teamCountSelect.value);
    }
    emitAction(
        'landflip_team_configure',
        payload,
        '팀 설정을 적용하지 못했습니다.'
    );
});

randomizeButton.addEventListener('click', () => {
    emitAction(
        'landflip_team_randomize',
        undefined,
        '참가자를 다시 배정하지 못했습니다.'
    );
});

startButton.addEventListener('click', () => {
    emitAction(
<<<<<<< HEAD:static/js/apps/game/landflip_host.js
        'landflip_start',
        {
            map_size: mapSizeSelect.value,
            round_duration_seconds: Number(roundDurationSelect.value),
=======
        'landfliip_start',
        {
            map_size: mapSizeSelect.value,
            duration_minutes: Number(durationSelect.value),
>>>>>>> 428a11226cadd6b45b8e8cf3bb2f7b61af4d1fde:static/js/apps/game/landfliip_host.js
        },
        '게임을 시작하지 못했습니다.'
    );
});

endButton.addEventListener('click', () => {
    emitAction('landflip_end', undefined, '게임을 종료하지 못했습니다.');
});

resetButton.addEventListener('click', () => {
    emitAction(
        'landflip_reset',
        undefined,
        '팀 설정 화면으로 돌아가지 못했습니다.'
    );
});

socket.on('landflip_host_state', renderState);
socket.on('landflip_game_state', (gameState) => {
    if (!state) return;
    state = { ...state, ...gameState };
    renderState({ ok: true, ...state });
});
socket.on('landflip_tile_changed', (change) => {
    if (!state || !change) return;
    const team = state.teams.find((item) => item.id === change.team_id);
    if (!team) return;
    map.applyChange(change.q, change.r, change.team_id, team.color);
    renderScoreboard();
});
socket.on('connect', syncState);
syncState();
