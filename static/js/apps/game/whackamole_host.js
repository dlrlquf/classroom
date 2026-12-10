const startButton = document.querySelector('#whackamole-start');
const stopButton = document.querySelector('#whackamole-stop');
const status = document.querySelector('#whackamole-status');
const roomsList = document.querySelector('#whackamole-rooms');
const leagueBoard = document.querySelector('#whackamole-league-board');
const standingsBody = document.querySelector('#whackamole-standings');
const leagueHistory = document.querySelector('#whackamole-league-history');
const tournamentBoard = document.querySelector('#whackamole-tournament-board');
const tournamentBracket = document.querySelector(
    '#whackamole-tournament-bracket'
);
const roundDuration = document.querySelector('#whackamole-round-duration');
const minimumMoleExposure = document.querySelector('#whackamole-minimum-exposure');
const competitionMode = document.querySelector('#whackamole-competition-mode');
const gameCount = document.querySelector('#whackamole-game-count');

function formatScore(score) {
    const value = Number(score);
    return Number.isFinite(value) ? value.toFixed(2) : '0.00';
}

function addCell(row, value, className) {
    const cell = document.createElement('td');
    cell.textContent = String(value);
    if (className) cell.className = className;
    row.appendChild(cell);
}

function renderLeagueBoard(state) {
    const isLeague = state.competition_mode === 'league';
    leagueBoard.hidden = !isLeague;
    if (!isLeague) return;

    standingsBody.replaceChildren();
    const standings = state.league_standings || [];
    if (standings.length === 0) {
        const row = document.createElement('tr');
        const cell = document.createElement('td');
        cell.colSpan = 8;
        cell.textContent = '게임을 시작하면 순위가 표시됩니다.';
        row.appendChild(cell);
        standingsBody.appendChild(row);
    }
    standings.forEach((player) => {
        const row = document.createElement('tr');
        addCell(row, player.rank);
        addCell(row, player.name, 'whackamole-player-name');
        addCell(row, `${formatScore(player.score)}점`);
        addCell(row, player.wins);
        addCell(row, player.draws);
        addCell(row, player.losses);
        addCell(row, player.played);
        addCell(row, player.byes);
        standingsBody.appendChild(row);
    });

    leagueHistory.replaceChildren();
    const games = state.league_history || [];
    if (games.length === 0) {
        const item = document.createElement('li');
        item.textContent = '완료된 경기가 없습니다.';
        leagueHistory.appendChild(item);
        return;
    }

    games.forEach((game) => {
        const item = document.createElement('li');
        const matches = game.matches.map((match) => {
            const first = match.players[0];
            const second = match.players[1];
            const outcome = match.winner === '무승부'
                ? '무승부'
                : `${match.winner} 승`;
            return `${first.name} ${formatScore(first.score)} : `
                + `${formatScore(second.score)} ${second.name} (${outcome})`;
        });
        const byeText = game.byes.length
            ? ` · 부전승: ${game.byes.join(', ')}`
            : '';
        item.textContent = `${game.game_number}경기 · `
            + `${matches.join(' / ') || '대진 없음'}${byeText}`;
        leagueHistory.appendChild(item);
    });
}

function renderTournamentBoard(state) {
    const isTournament = state.competition_mode === 'tournament';
    tournamentBoard.hidden = !isTournament;
    if (!isTournament) return;

    tournamentBracket.replaceChildren();
    const rounds = state.tournament_bracket || [];
    if (rounds.length === 0) {
        const empty = document.createElement('p');
        empty.textContent = '게임을 시작하면 대진표가 표시됩니다.';
        tournamentBracket.appendChild(empty);
        return;
    }

    rounds.forEach((round) => {
        const section = document.createElement('section');
        section.className = 'whackamole-bracket-round';
        const heading = document.createElement('h4');
        heading.textContent = `${round.round_number}라운드 · ${round.status}`;
        section.appendChild(heading);

        if (round.byes.length > 0) {
            const byes = document.createElement('p');
            byes.textContent = `부전승: ${round.byes.join(', ')}`;
            section.appendChild(byes);
        }

        const matches = document.createElement('ul');
        round.matches.forEach((match) => {
            const item = document.createElement('li');
            const first = match.players[0];
            const second = match.players[1];
            const result = match.winner
                ? ` · 진출: ${match.winner} · 탈락: `
                    + `${match.eliminated.join(', ')}`
                : round.status === '중단'
                    ? ' · 중단'
                    : ' · 진행 중';
            item.textContent = `${first.name} ${formatScore(first.score)} : `
                + `${formatScore(second.score)} ${second.name}${result}`;
            matches.appendChild(item);
        });
        section.appendChild(matches);
        tournamentBracket.appendChild(section);
    });

    if (state.winner) {
        const champion = document.createElement('p');
        champion.className = 'whackamole-champion';
        champion.textContent = `우승: ${state.winner}`;
        tournamentBracket.appendChild(champion);
    }
}

function renderWhackamoleState(state) {
    roundDuration.value = String(state.round_duration_seconds);
    competitionMode.value = state.competition_mode || 'league';
    gameCount.value = String(state.competition_game_count || 5);
    minimumMoleExposure.value = String(
        (state.minimum_mole_exposure_ms || 300) / 1000
    );
    renderLeagueBoard(state);
    renderTournamentBoard(state);
    roomsList.replaceChildren();
    (state.rooms || []).forEach((room, index) => {
        const item = document.createElement('li');
        item.textContent = `방 ${index + 1}: `
            + room.members.map((member) => {
                const role = member.role === 'mole' ? '두더지' : '망치';
                return member.name + ' (' + role + ', '
                    + formatScore(member.score) + '점 누적, 이번 '
                    + formatScore(member.match_score) + '점)';
            }).join(' · ');
        if (room.state && room.state.last_signal) {
            item.textContent += ' · 최근 신호: ' + room.state.last_signal
                + (room.state.last_signal === 'swing'
                    ? ' (' + (room.state.last_swing === 'hit' ? '명중' : '빗나감') + ')'
                    : '')
                + ' (' + room.state.last_actor + ', 구멍 '
                + room.state.last_hole_index + ', '
                + room.state.last_signal_time_ms + 'ms)';
        }
        if (state.game_completed && room.winner) {
            item.textContent += ' · 최종 승자: ' + room.winner;
        }
        roomsList.appendChild(item);
    });
    (state.unpaired || []).forEach((member) => {
        const item = document.createElement('li');
        item.textContent = `${member.name}: ${member.status || '짝 대기 중'}`;
        roomsList.appendChild(item);
    });

    const playing = state.phase === 'playing' || state.phase === 'starting';
    startButton.disabled = playing;
    stopButton.disabled = !playing;
    roundDuration.disabled = playing;
    minimumMoleExposure.disabled = playing;
    competitionMode.disabled = playing;
    gameCount.disabled = playing || competitionMode.value === 'tournament';
    startButton.textContent = state.phase === 'ended' ? '다시 시작' : '게임 시작';
    if (state.phase === 'starting') {
        status.textContent = '다음 라운드 역할 안내 중입니다.';
    } else if (state.phase === 'playing') {
        status.textContent = (state.competition_mode === 'tournament'
            ? `${state.tournament_round_number}/${state.tournament_total_rounds}대회전 · `
            : `${state.competition_game_number}/${state.competition_game_count}게임 · `)
            + `${state.round_number}/${state.total_rounds}라운드 진행 중 · `
            + `라운드당 ${state.round_duration_seconds}초`;
    } else if (state.phase === 'ended') {
        status.textContent = `게임 종료 · 최종 승자: ${state.winner || '없음'}`;
    } else {
        status.textContent = '게임을 시작해 참가자 화면과 동기화하세요.';
    }
}

socket.on('connect', () => {
    socket.emit('whackamole_sync', (response) => {
        if (response && response.ok) renderWhackamoleState(response);
        else {
            status.textContent = (response && response.message)
                || '게임 상태를 불러오지 못했습니다.';
            startButton.disabled = true;
        }
    });
});

socket.on('whackamole_state', renderWhackamoleState);

startButton.addEventListener('click', () => {
    startButton.disabled = true;
    socket.emit('whackamole_start', {
        competition_mode: competitionMode.value,
        competition_game_count: Number(gameCount.value),
        round_duration_seconds: Number(roundDuration.value),
        minimum_mole_exposure_seconds: Number(minimumMoleExposure.value),
    }, (response) => {
        if (!response || !response.ok) {
            status.textContent = (response && response.message)
                || '게임을 시작하지 못했습니다.';
            startButton.disabled = false;
            return;
        }
        renderWhackamoleState(response);
    });
});

competitionMode.addEventListener('change', () => {
    gameCount.disabled = competitionMode.value === 'tournament';
});

stopButton.addEventListener('click', () => {
    stopButton.disabled = true;
    socket.emit('whackamole_stop', (response) => {
        if (!response || !response.ok) {
            status.textContent = (response && response.message)
                || '게임을 종료하지 못했습니다.';
            stopButton.disabled = false;
            return;
        }
        renderWhackamoleState(response);
    });
});
