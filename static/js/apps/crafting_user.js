registerUserApp('crafting', (root) => {
    const scope = createSocketScope();
    const status = root.querySelector('#crafting-user-status');
    const choice = root.querySelector('#crafting-team-choice');
    const teamSection = root.querySelector('#crafting-my-team');
    const teamName = root.querySelector('#crafting-my-team-name');
    const members = root.querySelector('#crafting-my-team-members');
    const preparation = root.querySelector('#crafting-preparation');
    const goodsCount = root.querySelector('#crafting-goods-count');
    const goodsList = root.querySelector('#crafting-goods-list');
    const saveGoodsButton = root.querySelector('#crafting-goods-save');
    const game = root.querySelector('#crafting-game');
    const gameTeam = root.querySelector('#crafting-game-team');
    const gameStatus = root.querySelector('#crafting-game-status');
    const drawButton = root.querySelector('#crafting-draw');
    const pendingAction = root.querySelector('#crafting-pending-action');
    const pendingResource = root.querySelector('#crafting-pending-resource');
    const energyButton = root.querySelector('#crafting-use-energy');
    const craftButton = root.querySelector('#crafting-craft-product');
    const keepButton = root.querySelector('#crafting-keep-resource');
    const heldResources = root.querySelector('#crafting-held-resources');
    const madeProducts = root.querySelector('#crafting-made-products');
    const teamScores = root.querySelector('#crafting-team-scores');
    let selectedGoods = [];
    let selectionDirty = false;
    let currentState = null;

    function renderTeam(state) {
        choice.replaceChildren();
        members.replaceChildren();
        if (state.team && state.team.members) {
            teamSection.hidden = false;
            teamName.textContent = state.team.name;
            state.team.members.forEach((member) => {
                const item = document.createElement('li');
                item.textContent = member.name;
                members.appendChild(item);
            });
        } else {
            teamSection.hidden = true;
        }

        if (state.phase !== 'setup') {
            choice.hidden = true;
            return;
        }
        if (state.mode === 'participant') {
            choice.hidden = false;
            state.teams.forEach((team) => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'item-btn';
                button.textContent = `${team.name} (${team.member_count}명)`;
                button.disabled = Boolean(state.team && state.team.id === team.id);
                button.addEventListener('click', () => {
                    button.disabled = true;
                    socket.emit(
                        'crafting_team_choose',
                        { team_id: team.id },
                        (response) => {
                            if (!response || !response.ok) {
                                status.textContent = (response && response.message)
                                    || '팀을 선택하지 못했습니다.';
                                button.disabled = Boolean(
                                    state.team && state.team.id === team.id
                                );
                            }
                        }
                    );
                });
                choice.appendChild(button);
            });
            status.textContent = state.team
                ? '팀을 선택했습니다.'
                : '참가할 팀을 선택해 주세요.';
        } else {
            choice.hidden = true;
            status.textContent = state.team
                ? '팀 배정이 완료되었습니다.'
                : '호스트가 팀을 배정할 때까지 기다려 주세요.';
        }
    }

    function renderPreparation(state) {
        if (!state.in_current_game) {
            preparation.hidden = true;
            return;
        }
        preparation.hidden = false;
        if (!selectionDirty) {
            selectedGoods = state.selected_goods.slice();
        }
        goodsList.replaceChildren();
        state.products.forEach((product) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'crafting-good-option';
            button.classList.toggle(
                'selected',
                selectedGoods.includes(product.id)
            );
            button.setAttribute(
                'aria-pressed',
                String(selectedGoods.includes(product.id))
            );
            button.textContent =
                product.icon + ' ' + product.name + ' (' + product.resource_name + ')';
            button.addEventListener('click', () => {
                const index = selectedGoods.indexOf(product.id);
                if (index >= 0) {
                    selectedGoods.splice(index, 1);
                } else if (selectedGoods.length < 8) {
                    selectedGoods.push(product.id);
                }
                selectionDirty = true;
                renderPreparation(state);
            });
            goodsList.appendChild(button);
        });
        goodsCount.textContent = selectedGoods.length + ' / 8개 선택'
            + (state.selection_saved && !selectionDirty ? ' · 저장됨' : '');
        saveGoodsButton.disabled = selectedGoods.length !== 8;
    }

    function appendItems(container, items, labelForItem) {
        container.replaceChildren();
        if (!items.length) {
            const empty = document.createElement('li');
            empty.textContent = '없음';
            container.appendChild(empty);
            return;
        }
        items.forEach((item) => {
            const row = document.createElement('li');
            row.textContent = labelForItem(item);
            container.appendChild(row);
        });
    }

    function resolveSpecial(action) {
        energyButton.disabled = true;
        craftButton.disabled = true;
        keepButton.disabled = true;
        socket.emit('crafting_resolve_special', { action }, (response) => {
            if (!response || !response.ok) {
                gameStatus.textContent = (response && response.message)
                    || '자원 사용 방법을 저장하지 못했습니다.';
                energyButton.disabled = false;
                craftButton.disabled = false;
                keepButton.disabled = false;
            }
        });
    }

    function renderGame(state) {
        game.hidden = false;
        if (!state.team_game || !state.player) {
            game.hidden = true;
            return;
        }
        const teamGame = state.team_game;
        const player = state.player;
        gameTeam.textContent = state.team.name;
        if (teamGame.finished) {
            gameStatus.textContent = '팀의 자원이 모두 소진되어 게임이 끝났습니다.';
        } else if (state.pending_action) {
            gameStatus.textContent = '뽑은 자원을 에너지나 물건으로 사용하세요.';
        } else if (state.is_my_turn) {
            gameStatus.textContent = '내 차례입니다. 남은 자원: '
                + teamGame.deck_remaining + '장';
        } else {
            gameStatus.textContent = (teamGame.current_player_name || '다른 참가자')
                + ' 차례입니다. 남은 자원: ' + teamGame.deck_remaining + '장';
        }
        drawButton.disabled = !state.is_my_turn
            || teamGame.finished
            || Boolean(state.pending_action);

        pendingAction.hidden = !state.pending_action;
        if (state.pending_action) {
            pendingResource.textContent = '뽑은 자원: '
                + state.pending_action.resource.name;
            energyButton.hidden = !state.pending_action.can_energy;
            craftButton.hidden = !state.pending_action.can_craft;
            keepButton.hidden = !state.pending_action.can_keep;
            energyButton.disabled = false;
            craftButton.disabled = false;
            keepButton.disabled = false;
        }

        appendItems(
            heldResources,
            player.held,
            (resource) => resource.icon + ' ' + resource.name
        );
        appendItems(
            madeProducts,
            player.crafted,
            (product) => product.name
        );
        appendItems(
            teamScores,
            teamGame.members,
            (member) => member.name + ': ' + member.crafted_count + '개'
        );
    }

    function renderState(state) {
        currentState = state;
        if (state.message) {
            status.textContent = state.message;
        } else {
            renderTeam(state);
        }
        preparation.hidden = state.phase !== 'preparing';
        game.hidden = state.phase !== 'playing' && state.phase !== 'finished';
        if (state.phase === 'preparing') {
            renderPreparation(state);
            if (state.team_preparation) {
                status.textContent = '팀 준비 현황: '
                    + state.team_preparation.ready_count + ' / '
                    + state.team_preparation.member_count + '명 저장 완료';
            }
        } else if (state.phase === 'playing' || state.phase === 'finished') {
            renderGame(state);
            status.textContent = state.phase === 'finished'
                ? '모든 팀의 게임이 종료되었습니다.'
                : '팀별로 차례에 맞춰 자원을 뽑고 있습니다.';
        }
    }

    saveGoodsButton.addEventListener('click', () => {
        if (selectedGoods.length !== 8) return;
        saveGoodsButton.disabled = true;
        socket.emit('crafting_select_goods', { goods: selectedGoods }, (response) => {
            saveGoodsButton.disabled = false;
            if (!response || !response.ok) {
                status.textContent = (response && response.message)
                    || '물건 선택을 저장하지 못했습니다.';
                return;
            }
            selectedGoods = response.goods;
            selectionDirty = false;
            if (currentState) {
                currentState.selected_goods = response.goods.slice();
                currentState.selection_saved = true;
            }
            status.textContent = '물건 8개를 저장했습니다.';
            if (currentState) renderPreparation(currentState);
        });
    });

    drawButton.addEventListener('click', () => {
        drawButton.disabled = true;
        socket.emit('crafting_draw', (response) => {
            if (!response || !response.ok) {
                gameStatus.textContent = (response && response.message)
                    || '자원을 뽑지 못했습니다.';
                drawButton.disabled = false;
            }
        });
    });

    energyButton.addEventListener('click', () => resolveSpecial('energy'));
    craftButton.addEventListener('click', () => resolveSpecial('craft'));
    keepButton.addEventListener('click', () => resolveSpecial('keep'));

    scope.on('crafting_team_state', renderState);
    scope.on('connect', () => {
        socket.emit('crafting_team_sync', (response) => {
            if (response && response.ok) renderState(response);
            else status.textContent = (response && response.message)
                || '팀 상태를 불러오지 못했습니다.';
        });
    });
    socket.emit('crafting_team_sync', (response) => {
        if (response && response.ok) renderState(response);
        else status.textContent = (response && response.message)
            || '팀 상태를 불러오지 못했습니다.';
    });

    return () => scope.dispose();
});
