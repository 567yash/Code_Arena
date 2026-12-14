function displayAchievementNotifications(notifications) {
    if (!notifications || notifications.length === 0) {
        return;
    }

    let container = document.getElementById("achievement-notification-container");
    if (!container) {
        container = document.createElement("div");
        container.id = "achievement-notification-container";
        container.className = "achievement-notification-container";
        container.setAttribute("aria-live", "polite");
        document.body.appendChild(container);
    }

    notifications.forEach(function (notification, index) {
        window.setTimeout(function () {
            const item = document.createElement("article");
            item.className = "achievement-notification";
            item.setAttribute("role", "status");

            const title = document.createElement("strong");
            title.textContent = notification.title || "Achievement Unlocked";
            const description = document.createElement("span");
            description.textContent = notification.description || "";

            item.appendChild(title);
            item.appendChild(description);
            container.appendChild(item);

            window.setTimeout(function () {
                item.remove();
            }, 5000);
        }, index * 5200);
    });
}

function initializeAchievementNotifications() {
    const dataElement = document.getElementById("achievement-notifications");
    if (!dataElement) {
        return;
    }
    try {
        displayAchievementNotifications(JSON.parse(dataElement.textContent || "[]"));
    } catch (error) {
        return;
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeAchievementNotifications);
} else {
    initializeAchievementNotifications();
}

function startChallengeTimer() {
    const timerElement = document.getElementByById("challenge-timer");
    if (!timerElement) {
        return;
    }

    const display = document.getElementById("timer-display");
    const deadline = Number(timerElement.dataset.deadline);
    const levelId = timerElement.dataset.levelId;
    const csrfToken = timerElement.dataset.csrf;
    let expired = false;
    let intervalId = null;

    function remainingSeconds() {
        return Math.max(0, deadline - Math.floor(Date.now() / 1000));
    }

    function pauseChallenge() {
        if (expired) {
            return;
        }

        const remaining = remainingSeconds();
        const body = new URLSearchParams();
        body.append("level_id", levelId);
        body.append("remaining_seconds", String(remaining));
        body.append("csrf_token", csrfToken);

        if (navigator.sendBeacon) {
            navigator.sendBeacon("/pause-challenge", body);
        }

        if (intervalId !== null) {
            window.clearInterval(intervalId);
            intervalId = null;
        }
    }

    function updateTimer() {
        const remaining = remainingSeconds();

        if (remaining <= 0) {
            display.textContent = "00:00";
            if (!expired) {
                expired = true;
                const message = document.createElement("p");
                message.innerHTML = "<strong>Time completed. You can continue coding.</strong>";
                timerElement.after(message);
            }
            return;
        }

        const minutes = Math.floor(remaining / 60);
        const seconds = remaining % 60;
        display.textContent =
            String(minutes).padStart(2, "0") + ":" +
            String(seconds).padStart(2, "0");
    }

    updateTimer();
    intervalId = window.setInterval(updateTimer, 1000);

    window.addEventListener("pagehide", pauseChallenge);
    window.addEventListener("beforeunload", pauseChallenge);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startChallengeTimer);
} else {
    startChallengeTimer();
}

function pollWaitingBattleRoom() {
    const battleRoom = document.querySelector(
        '.battle-room[data-room-status="Waiting"]'
    );
    if (!battleRoom) {
        return;
    }

    window.setInterval(function () {
        window.location.reload();
    }, 5000);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", pollWaitingBattleRoom);
} else {
    pollWaitingBattleRoom();
}

function startBattleTimer() {
    const timerElement = document.getElementById("battle-timer");
    if (!timerElement) {
        return;
    }

    const matchId = timerElement.dataset.matchId;
    let remaining = Number(timerElement.dataset.remaining || 0);

    function renderRemaining() {
        const safeRemaining = Math.max(0, remaining);
        const minutes = Math.floor(safeRemaining / 60);
        const seconds = safeRemaining % 60;
        timerElement.textContent =
            String(minutes).padStart(2, "0") + ":" +
            String(seconds).padStart(2, "0");

        if (safeRemaining <= 0) {
            document.getElementById("battle-time-up").hidden = false;
        }
    }

    function syncRemaining() {
        fetch("/battle-status?match_id=" + encodeURIComponent(matchId), {
            credentials: "same-origin"
        })
            .then(function (response) {
                if (!response.ok) {
                    throw new Error("Timer unavailable");
                }
                return response.json();
            })
            .then(function (timer) {
                remaining = Number(timer.remaining_seconds || 0);
                renderRemaining();
                displayAchievementNotifications(timer.achievement_notifications);
                if (timer.player_scores) {
                    const teamAScore = document.getElementById("team-a-score");
                    const teamBScore = document.getElementById("team-b-score");
                    if (teamAScore) {
                        teamAScore.textContent = String(timer.team_a_score || 0);
                    }
                    if (teamBScore) {
                        teamBScore.textContent = String(timer.team_b_score || 0);
                    }
                    const playerScoreList = document.getElementById("battle-player-scores");
                    if (playerScoreList) {
                        playerScoreList.innerHTML = "";
                        timer.player_scores.forEach(function (player) {
                            const item = document.createElement("li");
                            item.textContent =
                                "Side " + player.side + " - " + player.username +
                                ": " + player.score + " points, " +
                                player.attempts + " attempts";
                            playerScoreList.appendChild(item);
                        });
                    }
                }
                if (timer.status === "Completed") {
                    window.location.reload();
                }
            })
            .catch(function () {
                renderRemaining();
            });
    }

    renderRemaining();
    window.setInterval(function () {
        if (remaining > 0) {
            remaining -= 1;
        }
        renderRemaining();
    }, 1000);
    window.setInterval(syncRemaining, 5000);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startBattleTimer);
} else {
    startBattleTimer();
}

function setupBattleActions() {
    const form = document.getElementById("battle-code-form");
    if (!form) {
        return;
    }

    const matchId = form.querySelector('[name="match_id"]').value;
    const csrfToken = form.querySelector('[name="csrf_token"]').value;
    const codeInput = document.getElementById("battle-code");
    const customInput = document.getElementById("battle-custom-input");
    const runButton = document.getElementById("battle-run-button");
    const submitButton = document.getElementById("battle-submit-button");
    const runStatus = document.getElementById("battle-run-status");
    const runOutput = document.getElementById("battle-run-output");
    const runError = document.getElementById("battle-run-error");
    const submissionStatus = document.getElementById("battle-submission-status");

    function disableAtTimeUp() {
        const timeUp = document.getElementById("battle-time-up");
        if (timeUp && !timeUp.hidden) {
            runButton.disabled = true;
            submitButton.disabled = true;
        }
    }

    runButton.addEventListener("click", function () {
        const body = new URLSearchParams();
        body.append("csrf_token", csrfToken);
        body.append("match_id", matchId);
        body.append("code", codeInput.value);
        body.append("custom_input", customInput.value);

        fetch("/battle-run-code", {
            method: "POST",
            credentials: "same-origin",
            headers: {"Content-Type": "application/x-www-form-urlencoded"},
            body: body.toString()
        })
            .then(function (response) {
                return response.json().then(function (data) {
                    return {ok: response.ok, data: data};
                });
            })
            .then(function (result) {
                runStatus.textContent = result.data.status || result.data.error || "";
                runOutput.textContent = result.data.output || "";
                runError.textContent =
                    result.data.compile_output ||
                    result.data.stderr ||
                    "";
                if (!result.ok && result.data.error === "Time up") {
                    document.getElementById("battle-time-up").hidden = false;
                }
                disableAtTimeUp();
            })
            .catch(function () {
                runStatus.textContent = "Unable to run battle code.";
            });
    });

    form.addEventListener("submit", function (event) {
        event.preventDefault();

        const body = new URLSearchParams();
        body.append("csrf_token", csrfToken);
        body.append("match_id", matchId);
        body.append("code", codeInput.value);

        fetch("/battle-submit", {
            method: "POST",
            credentials: "same-origin",
            headers: {"Content-Type": "application/x-www-form-urlencoded"},
            body: body.toString()
        })
            .then(function (response) {
                return response.json().then(function (data) {
                    return {ok: response.ok, data: data};
                });
            })
            .then(function (result) {
                if (!result.ok) {
                    submissionStatus.textContent = result.data.error || "Submission failed.";
                    if (result.data.error === "Time up") {
                        document.getElementById("battle-time-up").hidden = false;
                    }
                    disableAtTimeUp();
                    return;
                }

                displayAchievementNotifications(result.data.achievement_notifications);
                submissionStatus.textContent =
                    "Status: " + result.data.status +
                    "; Passed: " + result.data.passed + "/" + result.data.total +
                    "; Attempt: " + result.data.attempt +
                    "; Earned points: " + result.data.points +
                    "; Battle score: " + result.data.score;
                if (result.data.status === "Accepted") {
                    submitButton.disabled = true;
                }
            })
            .catch(function () {
                submissionStatus.textContent = "Unable to submit battle code.";
            });
    });

    window.setInterval(disableAtTimeUp, 1000);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setupBattleActions);
} else {
    setupBattleActions();
}
