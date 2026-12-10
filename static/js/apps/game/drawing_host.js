const startButton = document.querySelector('#start-game-button');
const endButton = document.querySelector('#end-game-button');
const adminStatus = document.querySelector('#admin-status');
const statisticsSection = document.querySelector('#admin-statistics');
const statisticsTitle = document.querySelector('#statistics-title');
const statisticsContent = document.querySelector('#statistics-content');
const roundStatisticsSection = document.querySelector('#round-statistics-section');
const roundStatistics = document.querySelector('#round-statistics');
const playerScores = document.querySelector('#host-player-scores');
const drawingPreview = document.querySelector('#drawing-preview');
const drawingCanvas = document.querySelector('#host-drawing-canvas');
const solverCount = document.querySelector('#host-solver-count');
const drawingContext = drawingCanvas.getContext('2d');
let lastDrawingPoint = null;
let latestPlayers = [];
let settledRanks = new Map();
let scoreboardInitialized = false;
let lastPhase = null;

function sortedPlayers(players) {
    return players.slice().sort((a, b) => {
        const scoreDifference = b.score - a.score;
        if (scoreDifference) return scoreDifference;
        const aTime = a.average_seconds === null ? Infinity : a.average_seconds;
        const bTime = b.average_seconds === null ? Infinity : b.average_seconds;
        return aTime - bTime || a.nickname.localeCompare(b.nickname, 'ko');
    });
}

function rankChange(previousRank, currentRank) {
    if (previousRank === undefined) {
        return { text: '신규', className: 'rank-change-new' };
    }
    if (previousRank > currentRank) {
        return {
            text: '▲ ' + (previousRank - currentRank),
            className: 'rank-change-up'
        };
    }
    if (previousRank < currentRank) {
        return {
            text: '▼ ' + (currentRank - previousRank),
            className: 'rank-change-down'
        };
    }
    return { text: '유지', className: 'rank-change-steady' };
}

function renderScoreboard(players, showChanges) {
    const rankedPlayers = sortedPlayers(players);
    const previousRects = new Map(
        Array.from(playerScores.children, (item) => [
            item.dataset.nickname,
            item.getBoundingClientRect()
        ])
    );
    const rows = rankedPlayers.slice(0, 5).map((player, index) => {
        const row = document.createElement('li');
        row.className = 'host-scoreboard-row';
        row.dataset.nickname = player.nickname;

        const rank = document.createElement('span');
        rank.className = 'host-scoreboard-rank';
        rank.textContent = (index + 1) + '위';
        row.appendChild(rank);

        const name = document.createElement('span');
        name.className = 'host-scoreboard-name';
        name.textContent = player.nickname;
        row.appendChild(name);

        const score = document.createElement('span');
        score.className = 'host-scoreboard-score';
        score.dataset.playerScore = '';
        score.textContent = '정답 ' + player.score + '개';
        row.appendChild(score);

        if (showChanges) {
            const change = rankChange(
                settledRanks.get(player.nickname),
                index + 1
            );
            const indicator = document.createElement('span');
            indicator.className = 'rank-change ' + change.className;
            indicator.textContent = change.text;
            row.appendChild(indicator);
        }
        return row;
    });

    playerScores.replaceChildren(...rows);
    if (showChanges) {
        const reduceMotion = window.matchMedia
            && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        rows.forEach((row) => {
            const previous = previousRects.get(row.dataset.nickname);
            if (reduceMotion || typeof row.animate !== 'function') return;
            if (!previous) {
                row.animate(
                    [
                        { opacity: 0, transform: 'translateY(12px)' },
                        { opacity: 1, transform: 'translateY(0)' }
                    ],
                    { duration: 450, easing: 'ease-out' }
                );
                return;
            }
            const current = row.getBoundingClientRect();
            const x = previous.left - current.left;
            const y = previous.top - current.top;
            if (x || y) {
                row.animate(
                    [
                        { transform: 'translate(' + x + 'px, ' + y + 'px)' },
                        { transform: 'translate(0, 0)' }
                    ],
                    { duration: 650, easing: 'ease-out' }
                );
            }
        });
        const indicators = playerScores.querySelectorAll('.rank-change');
        window.setTimeout(() => {
            indicators.forEach((indicator) => {
                indicator.classList.add('rank-change-hidden');
            });
        }, 2400);
    }
    settledRanks = new Map(
        rankedPlayers.map((player, index) => [player.nickname, index + 1])
    );
    scoreboardInitialized = true;
}

function updateLiveScores(players) {
    const scores = new Map(players.map((player) => [player.nickname, player.score]));
    playerScores.querySelectorAll('.host-scoreboard-row').forEach((row) => {
        const score = scores.get(row.dataset.nickname);
        if (score === undefined) return;
        row.querySelector('[data-player-score]').textContent = '정답 ' + score + '개';
    });
}

function drawStroke(stroke, previousPoint) {
    drawingContext.save();
    drawingContext.strokeStyle = stroke.color;
    drawingContext.lineWidth = stroke.width;
    drawingContext.lineCap = 'round';
    drawingContext.lineJoin = 'round';
    stroke.points.forEach((point, index) => {
        const from = index === 0 ? (stroke.begin ? point : previousPoint) : stroke.points[index - 1];
        if (!from) return;
        drawingContext.beginPath();
        drawingContext.moveTo(from[0], from[1]);
        drawingContext.lineTo(point[0], point[1]);
        drawingContext.stroke();
    });
    drawingContext.restore();
}

function replaceDrawing(strokes) {
    drawingContext.clearRect(0, 0, drawingCanvas.width, drawingCanvas.height);
    lastDrawingPoint = null;
    strokes.forEach((stroke) => {
        drawStroke(stroke, null);
        lastDrawingPoint = stroke.points[stroke.points.length - 1];
    });
}

function renderStatistics(statistics, topFiveOnly = false) {
    statisticsSection.hidden = false;
    statisticsTitle.textContent = topFiveOnly ? '최종 순위 · 상위 5명' : '게임 통계';
    roundStatisticsSection.hidden = topFiveOnly;
    statisticsContent.replaceChildren();
    roundStatistics.replaceChildren();
    const players = topFiveOnly
        ? statistics.players.slice(0, 5)
        : statistics.players;
    players.forEach((player, index) => {
        const row = document.createElement('p');
        row.textContent = topFiveOnly
            ? (index + 1) + '위 · ' + player.nickname + ' · 정답 '
                + player.correct_count + '개'
            : player.nickname + ' · 정답 ' + player.correct_count + '개 · '
                + (player.average_seconds === null
                    ? '정답 없음'
                    : '평균 정답 시간 ' + player.average_seconds + '초');
        statisticsContent.appendChild(row);
    });
    statistics.rounds.forEach((round) => {
        const row = document.createElement('li');
        row.textContent = round.number + '라운드 · ' + round.drawer + ' · '
            + round.word + ' · 정답 ' + round.correct_count + '명 · ' + round.seconds + '초';
        roundStatistics.appendChild(row);
    });
}

function renderState(state, updateScoreboard = true) {
    const players = state.players || [];
    latestPlayers = players;
    const startingNewGame = lastPhase === 'finished' && state.phase === 'playing';
    if (updateScoreboard) {
        if (
            state.phase !== 'playing'
            || !scoreboardInitialized
            || startingNewGame
        ) {
            renderScoreboard(players, false);
        } else {
            updateLiveScores(players);
        }
    }
    lastPhase = state.phase;
    startButton.disabled = players.length < 2 || state.phase === 'playing';
    endButton.disabled = state.phase !== 'playing';
    startButton.textContent = state.phase === 'finished' ? '다시 시작' : '게임 시작';
    if (startingNewGame) {
        statisticsSection.hidden = true;
        roundStatisticsSection.hidden = false;
    }
    drawingPreview.hidden = state.phase !== 'playing';
    solverCount.textContent = state.round
        ? '정답자 ' + state.round.solved_count + '명'
        : '정답자 0명';
    if (state.phase === 'playing') {
        adminStatus.textContent = state.theme + ' 테마로 게임 중입니다.';
    } else if (state.phase === 'finished') {
        adminStatus.textContent = '게임이 끝났습니다.';
    } else {
        adminStatus.textContent = players.length < 2
            ? '게임 시작에는 참가자가 2명 이상 필요합니다.'
            : '참가자 준비 완료. 게임을 시작할 수 있습니다.';
    }
}

socket.on('connect', () => {
    socket.emit('host_join', (response) => {
        if (!response || !response.ok) {
            adminStatus.textContent = (response && response.message)
                || '관리자 연결에 실패했습니다.';
            startButton.disabled = true;
        }
    });
});

socket.on('host_game_state', renderState);
socket.on('game_error', (data) => {
    adminStatus.textContent = data.message;
    startButton.disabled = false;
});
socket.on('host_game_finished', (data) => {
    if (data.top_five_only) {
        renderScoreboard(data.state.players, false);
    }
    renderState(data.state, false);
    renderStatistics(data.statistics, data.top_five_only === true);
    if (data.top_five_only) {
        adminStatus.textContent = '게임을 종료했습니다. 최종 상위 5명입니다.';
    }
});
socket.on('round_finished', () => renderScoreboard(latestPlayers, true));
socket.on('host_round_started', (round) => {
    adminStatus.textContent = '라운드 ' + round.number + ' / ' + round.total
        + ' · ' + round.drawer_name + '님이 그림을 그리고 있습니다.';
    replaceDrawing([]);
});
socket.on('drawing_cleared', () => replaceDrawing([]));
socket.on('drawing_state', (data) => replaceDrawing(data.strokes));
socket.on('drawing_strokes', (data) => {
    data.strokes.forEach((stroke) => {
        drawStroke(stroke, stroke.begin ? null : lastDrawingPoint);
        lastDrawingPoint = stroke.points[stroke.points.length - 1];
    });
});

startButton.addEventListener('click', () => {
    startButton.disabled = true;
    socket.emit('game_start', (response) => {
        if (!response || !response.ok) {
            adminStatus.textContent = (response && response.message)
                || '게임을 시작하지 못했습니다.';
            startButton.disabled = false;
        }
    });
});

endButton.addEventListener('click', () => {
    endButton.disabled = true;
    socket.emit('game_end', (response) => {
        if (!response || !response.ok) {
            adminStatus.textContent = (response && response.message)
                || '게임을 종료하지 못했습니다.';
            endButton.disabled = false;
        }
    });
});
