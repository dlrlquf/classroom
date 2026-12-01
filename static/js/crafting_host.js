const modeSelect = document.querySelector('#crafting-team-mode');
const countSelect = document.querySelector('#crafting-team-count');
const configureButton = document.querySelector('#crafting-team-configure');
const randomizeButton = document.querySelector('#crafting-team-randomize');
const prepareButton = document.querySelector('#crafting-prepare');
const startButton = document.querySelector('#crafting-start');
const resetButton = document.querySelector('#crafting-reset');
const teamsContainer = document.querySelector('#crafting-host-teams');
const resultsSection = document.querySelector('#crafting-game-results');
const teamGamesContainer = document.querySelector('#crafting-team-games');
const status = document.querySelector('#crafting-team-status');
const teamNamesById = new Map();

function startTeamNameEdit(team, heading, title, editButton) {
    const input = document.createElement('input');
    input.type = 'text';
    input.maxLength = 12;
    input.value = team.name;
    input.className = 'crafting-team-name-input';
    input.setAttribute('aria-label', '팀 이름');

    const finish = () => {
        const name = input.value.trim() || `${team.id}팀`;
        title.textContent = name;
        team.name = name;
        teamNamesById.set(team.id, name);
        heading.replaceChildren(title, editButton);
    };

    input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
            input.blur();
        } else if (event.key === 'Escape') {
            input.value = team.name;
            input.blur();
        }
    });
    input.addEventListener('blur', finish);
    title.replaceChildren(input);
    input.focus();
    input.select();
}

function createTeamCard(team, state, participantsById) {
    const card = document.createElement('article');
    card.className = 'crafting-host-team';
    const heading = document.createElement('h3');
    heading.className = 'crafting-team-heading';
    const title = document.createElement('span');
    title.textContent = team.name;
    heading.appendChild(title);

    if (state.phase === 'setup') {
        const editButton = document.createElement('button');
        editButton.type = 'button';
        editButton.className = 'crafting-team-edit';
        editButton.textContent = '✏️';
        editButton.setAttribute('aria-label', `${team.name} 이름 바꾸기`);
        editButton.addEventListener('click', () => {
            startTeamNameEdit(team, heading, title, editButton);
        });
        heading.appendChild(editButton);
    }
    card.appendChild(heading);

    const memberList = document.createElement('ul');
    team.members.forEach((member) => {
        const row = document.createElement('li');
        const info = document.createElement('span');
        const participant = participantsById.get(member.id);
        let label = member.name;
        if (state.phase === 'preparing') {
            label += participant && participant.ready ? ' · 선택 완료' : ' · 선택 대기';
        } else if (participant && participant.online === false) {
            label += ' · 오프라인';
        }
        info.textContent = label;
        row.appendChild(info);

        if (state.mode === 'host' && state.phase === 'setup') {
            const select = document.createElement('select');
            state.teams.forEach((option) => {
                const choice = document.createElement('option');
                choice.value = String(option.id);
                choice.textContent = option.name;
                choice.selected = team.id === option.id;
                select.appendChild(choice);
            });
            select.addEventListener('change', () => {
                socket.emit('crafting_team_assign', {
                    client_id: member.id,
                    team_id: Number(select.value),
                });
            });
            row.appendChild(select);
        }
        if (state.phase === 'preparing' && participant
            && participant.selected_goods.length) {
            const goods = document.createElement('small');
            goods.textContent = participant.selected_goods
                .map((product) => product.name).join(' · ');
            row.appendChild(goods);
        }
        memberList.appendChild(row);
    });
    card.appendChild(memberList);
    return card;
}

function renderTeams(state) {
    teamsContainer.replaceChildren();
    const participantsById = new Map(
        state.participants.map((participant) => [participant.id, participant])
    );
    state.teams.forEach((team) => {
        if (!teamNamesById.has(team.id)) {
            teamNamesById.set(team.id, team.name);
        } else {
            team.name = teamNamesById.get(team.id);
        }
        teamsContainer.appendChild(createTeamCard(team, state, participantsById));
    });

    if (state.phase === 'setup' && state.mode === 'host' && state.unassigned.length) {
        const card = document.createElement('article');
        card.className = 'crafting-host-team crafting-unassigned';
        const heading = document.createElement('h3');
        heading.textContent = '미배정';
        card.appendChild(heading);
        const memberList = document.createElement('ul');
        state.unassigned.forEach((participant) => {
            const row = document.createElement('li');
            const name = document.createElement('span');
            name.textContent = participant.name;
            row.appendChild(name);
            const select = document.createElement('select');
            state.teams.forEach((team) => {
                const choice = document.createElement('option');
                choice.value = String(team.id);
                choice.textContent = team.name;
                select.appendChild(choice);
            });
            select.addEventListener('change', () => {
                socket.emit('crafting_team_assign', {
                    client_id: participant.id,
                    team_id: Number(select.value),
                });
            });
            row.appendChild(select);
            memberList.appendChild(row);
        });
        card.appendChild(memberList);
        teamsContainer.appendChild(card);
    }
}

function renderTeamGames(state) {
    teamGamesContainer.replaceChildren();
    state.team_games.forEach((team) => {
        const card = document.createElement('article');
        card.className = 'crafting-host-team';
        const heading = document.createElement('h3');
        heading.textContent = team.name + (team.finished ? ' · 종료' : ' · 진행 중');
        card.appendChild(heading);

        const remaining = document.createElement('p');
        remaining.textContent = '남은 자원: ' + team.deck_remaining + '장'
            + (team.current_player_name
                ? ' · 차례: ' + team.current_player_name
                : '');
        card.appendChild(remaining);

        const memberList = document.createElement('ul');
        team.members.forEach((member) => {
            const row = document.createElement('li');
            const info = document.createElement('span');
            info.textContent = member.name + ': ' + member.crafted_count + '개'
                + (member.online ? '' : ' · 오프라인');
            row.appendChild(info);
            const products = document.createElement('small');
            products.textContent = member.crafted.length
                ? member.crafted.map((product) => product.name).join(' · ')
                : '아직 만든 물건이 없습니다.';
            row.appendChild(products);
            if (member.held.length) {
                const held = document.createElement('small');
                held.textContent = '보관(사용 불가): '
                    + member.held.map((resource) => resource.name).join(' · ');
                row.appendChild(held);
            }
            memberList.appendChild(row);
        });
        card.appendChild(memberList);
        teamGamesContainer.appendChild(card);
    });
    resultsSection.hidden = state.team_games.length === 0;
}

function renderTeamState(state) {
    modeSelect.value = state.mode;
    countSelect.value = String(state.team_count);
    const inSetup = state.phase === 'setup';
    modeSelect.disabled = !inSetup;
    countSelect.disabled = !inSetup;
    configureButton.disabled = !inSetup;
    randomizeButton.hidden = !inSetup || state.mode !== 'random';
    randomizeButton.disabled = !inSetup;
    prepareButton.hidden = !inSetup;
    prepareButton.disabled = !inSetup;
    startButton.hidden = state.phase !== 'preparing';
    startButton.disabled = false;
    resetButton.hidden = state.phase === 'setup';
    resetButton.disabled = false;
    renderTeams(state);
    renderTeamGames(state);

    if (state.phase === 'setup') {
        status.textContent = state.unassigned.length
            ? '팀을 모두 배정한 뒤 준비를 시작하세요.'
            : '팀을 설정한 뒤 준비를 시작하세요.';
    } else if (state.phase === 'preparing') {
        const readyCount = state.participants.filter(
            (participant) => participant.ready
        ).length;
        status.textContent = '준비 단계: ' + readyCount + ' / '
            + state.participants.length + '명 선택 완료';
        startButton.disabled = readyCount !== state.participants.length;
    } else if (state.phase === 'playing') {
        status.textContent = '팀별 게임 진행 중입니다.';
    } else {
        status.textContent = '모든 팀의 게임이 종료되었습니다.';
    }
}

function emitHostAction(eventName, fallback, button) {
    socket.emit(eventName, (response) => {
        if (!response || !response.ok) {
            status.textContent = (response && response.message) || fallback;
            button.disabled = false;
        }
    });
}

function configureTeams() {
    configureButton.disabled = true;
    const teamCount = Number(countSelect.value);
    const names = Array.from(
        { length: teamCount },
        (_, index) => teamNamesById.get(index + 1) || `${index + 1}팀`
    );
    socket.emit('crafting_team_configure', {
        mode: modeSelect.value,
        team_count: teamCount,
        team_names: names,
    }, (response) => {
        configureButton.disabled = false;
        if (!response || !response.ok) {
            status.textContent = (response && response.message)
                || '팀 설정을 적용하지 못했습니다.';
            return;
        }
        status.textContent = '팀 설정을 적용했습니다.';
    });
}

countSelect.addEventListener('change', () => {
    status.textContent = '팀 수를 적용하려면 팀 설정을 적용하세요.';
});
configureButton.addEventListener('click', configureTeams);
randomizeButton.addEventListener('click', () => {
    randomizeButton.disabled = true;
    emitHostAction(
        'crafting_team_randomize',
        '참가자를 다시 배정하지 못했습니다.',
        randomizeButton
    );
});
prepareButton.addEventListener('click', () => {
    prepareButton.disabled = true;
    emitHostAction('crafting_prepare', '준비를 시작하지 못했습니다.', prepareButton);
});
startButton.addEventListener('click', () => {
    startButton.disabled = true;
    emitHostAction('crafting_start', '게임을 시작하지 못했습니다.', startButton);
});
resetButton.addEventListener('click', () => {
    resetButton.disabled = true;
    emitHostAction('crafting_reset', '게임을 초기화하지 못했습니다.', resetButton);
});

socket.on('connect', () => {
    socket.emit('crafting_team_sync', (response) => {
        if (response && response.ok) renderTeamState(response);
        else status.textContent = (response && response.message)
            || '팀 상태를 불러오지 못했습니다.';
    });
});
socket.on('crafting_team_state', renderTeamState);
socket.emit('crafting_team_sync', (response) => {
    if (response && response.ok) renderTeamState(response);
    else status.textContent = (response && response.message)
        || '팀 상태를 불러오지 못했습니다.';
});
