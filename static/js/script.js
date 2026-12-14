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
