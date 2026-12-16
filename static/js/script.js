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

function initializeRoomCodeCopy() {
    document.querySelectorAll("[data-copy-room]").forEach(function (button) {
        button.addEventListener("click", async function () {
            const code = button.dataset.copyRoom || "";
            try {
                await navigator.clipboard.writeText(code);
                const original = button.innerHTML;
                button.innerHTML = "Copied!";
                window.setTimeout(function () { button.innerHTML = original; }, 1400);
            } catch (error) {
                window.prompt("Copy room code", code);
            }
        });
    });
}

function initializeMindGameForm() {
    const form = document.getElementById("mindgame-answer-form");
    if (!form) return;
    const submit = document.getElementById("mindgame-submit");
    const status = document.getElementById("mindgame-submit-status");
    const options = form.querySelectorAll(".mindgame-option");
    const updateSelection = function () {
        let selected = false;
        options.forEach(function (card) {
            const radio = card.querySelector("input[type=radio]");
            const active = Boolean(radio && radio.checked);
            card.classList.toggle("mindgame-option-selected", active);
            if (active) selected = true;
        });
        if (submit) submit.disabled = !selected || form.dataset.processing === "true";
    };
    form.addEventListener("change", updateSelection);
    form.addEventListener("submit", function (event) {
        if (form.dataset.processing === "true" || !form.querySelector("input[name=option_id]:checked")) {
            event.preventDefault();
            return;
        }
        form.dataset.processing = "true";
        if (submit) {
            submit.disabled = true;
            submit.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Submitting…';
        }
        if (status) status.textContent = "Sending your answer…";
    });
    updateSelection();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeMindGameForm);
} else {
    initializeMindGameForm();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeRoomCodeCopy);
} else {
    initializeRoomCodeCopy();
}

function initializeCodingWorkspace() {
    document.querySelectorAll(".workspace-problem-card").forEach(function (card) {
        const editor = card.querySelector(".code-editor-input");
        const gutter = card.querySelector(".editor-gutter");
        if (editor && gutter) {
            const updateLines = function () {
                const count = Math.max(1, editor.value.split("\n").length);
                gutter.textContent = Array.from({length: count}, function (_, index) { return String(index + 1); }).join("\n");
                gutter.scrollTop = editor.scrollTop;
            };
            editor.addEventListener("input", updateLines);
            editor.addEventListener("scroll", function () { gutter.scrollTop = editor.scrollTop; });
            editor.addEventListener("keydown", function (event) {
                if (event.key === "Tab") {
                    event.preventDefault();
                    const start = editor.selectionStart;
                    const end = editor.selectionEnd;
                    editor.setRangeText("    ", start, end, "end");
                    updateLines();
                    editor.dispatchEvent(new Event("input", {bubbles: true}));
                }
            });
            updateLines();
        }

        const tabButtons = card.querySelectorAll("[data-result-tab]");
        const panels = card.querySelectorAll("[data-result-panel]");
        tabButtons.forEach(function (button) {
            button.addEventListener("click", function () {
                const target = button.dataset.resultTab;
                tabButtons.forEach(function (item) {
                    const active = item === button;
                    item.classList.toggle("tab-active", active);
                    item.setAttribute("aria-selected", active ? "true" : "false");
                });
                panels.forEach(function (panel) { panel.hidden = panel.dataset.resultPanel !== target; });
            });
        });

        const form = card.querySelector(".workspace-form");
        if (form) {
            form.addEventListener("submit", function (event) {
                if (form.dataset.processing === "true") {
                    event.preventDefault();
                    return;
                }
                form.dataset.processing = "true";
                form.querySelectorAll(".workspace-run, .workspace-submit").forEach(function (button) { button.disabled = true; });
                const spinner = form.querySelector(".workspace-loading");
                if (spinner) spinner.hidden = false;
            });
        }

        const fullscreen = card.querySelector("[data-editor-fullscreen]");
        if (fullscreen) fullscreen.addEventListener("click", function () {
            const column = card.querySelector(".workspace-editor-column");
            if (!column) return;
            const active = column.classList.toggle("workspace-editor-fullscreen");
            fullscreen.setAttribute("aria-pressed", active ? "true" : "false");
            const icon = fullscreen.querySelector("svg");
            if (icon) icon.setAttribute("data-lucide", active ? "minimize-2" : "maximize-2");
            if (window.lucide && window.lucide.createIcons) window.lucide.createIcons();
            if (active) card.scrollIntoView({block: "start", behavior: "smooth"});
        });
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeCodingWorkspace);
} else {
    initializeCodingWorkspace();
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
        if (remaining <= 60 &&
            window.CodeCat &&
            window.CodeCat.reactLowTime) {
            window.CodeCat.reactLowTime();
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
                if (remaining <= 60 && remaining > 0 &&
                    window.CodeCat && window.CodeCat.reactLowTime) {
                    window.CodeCat.reactLowTime();
                }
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
                    if (window.CodeCat && window.CodeCat.reactBattleComplete) {
                        window.CodeCat.reactBattleComplete(timer.winner_side);
                    }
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

function initializeCodeCat() {
    const widget = document.getElementById("codecat-widget");
    if (!widget) {
        return;
    }

    const message = document.getElementById("codecat-message");
    const mascot = document.getElementById("codecat-mascot");
    const mouth = document.getElementById("codecat-mouth");
    const enableButton = document.getElementById("codecat-enable");
    const muteButton = document.getElementById("codecat-mute");
    const modeSelect = document.getElementById("codecat-mode-select");
    const volumeInput = document.getElementById("codecat-volume");
    const micButton = document.getElementById("codecat-mic");
    const silenceButton = document.getElementById("codecat-silence");

    let mode = "text";
    let muted = false;
    let volume = 0.7;
    let recognition = null;
    let recognitionStarting = false;
    let recognitionSupported = false;
    let speaking = false;
    let speechQueue = [];
    let idleTimer = null;
    let lowTimeWarned = false;
    let idleConversationCount = 0;

    function setMessage(text) {
        message.textContent = text;
    }

    function stopMouth() {
        speaking = false;
        if (mascot) {
            mascot.classList.remove("codecat-speaking");
        }
    }

    function speakNext() {
        if (speaking || speechQueue.length === 0) {
            return;
        }
        if (!("speechSynthesis" in window) ||
            !("SpeechSynthesisUtterance" in window) ||
            mode !== "voice" ||
            muted ||
            volume <= 0) {
            speechQueue.shift();
            speakNext();
            return;
        }

        const text = speechQueue.shift();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.volume = volume;
        utterance.rate = 1.02;
        utterance.pitch = 1.25;

        const voices = window.speechSynthesis.getVoices();
        const friendlyVoice = voices.find(function (voice) {
            const name = voice.name.toLowerCase();
            return voice.lang &&
                voice.lang.toLowerCase().startsWith("en") &&
                (name.includes("friendly") ||
                 name.includes("samantha") ||
                 name.includes("zira") ||
                 name.includes("google"));
        }) || voices.find(function (voice) {
            return voice.lang &&
                voice.lang.toLowerCase().startsWith("en");
        });
        if (friendlyVoice) {
            utterance.voice = friendlyVoice;
        }

        speaking = true;
        if (mascot) {
            mascot.classList.add("codecat-speaking");
        }
        utterance.onend = function () {
            stopMouth();
            window.setTimeout(speakNext, 180);
        };
        utterance.onerror = function () {
            stopMouth();
            window.setTimeout(speakNext, 180);
        };
        window.speechSynthesis.speak(utterance);
    }

    function say(text) {
        setMessage(text);
        if (mode === "voice" && !muted && volume > 0) {
            speechQueue.push(text);
            speakNext();
        }
    }

    function stopSpeaking() {
        speechQueue = [];
        if ("speechSynthesis" in window) {
            window.speechSynthesis.cancel();
        }
        stopMouth();
    }

    function stopRecognition() {
        if (recognition) {
            try {
                recognition.stop();
            } catch (error) {
                // Recognition may already be stopped.
            }
        }
        recognitionStarting = false;
        if (mascot) {
            mascot.classList.remove("codecat-listening");
        }
    }

    function intentResponse(transcript) {
        const text = transcript.toLowerCase().trim();
        if (!text) {
            return "Are you ready to keep coding?";
        }
        if (text.includes("stop") ||
            text.includes("silence") ||
            text.includes("quiet")) {
            stopSpeaking();
            return "Okay buddy, staying quiet!";
        }
        if (text.includes("hello") ||
            text.includes("hey") ||
            text.includes("hi ")) {
            return "Hey buddy! How are you doing?";
        }
        if (text.includes("working") ||
            text.includes("code") ||
            text.includes("logic")) {
            return "How is your logic building going?";
        }
        if (text.includes("encourage") ||
            text.includes("motivate") ||
            text.includes("great") ||
            text.includes("help")) {
            return "You are doing great, programmer! Meow, stay focused!";
        }
        if (text.includes("approach") ||
            text.includes("why") ||
            text.includes("choose")) {
            return "I can help you think about the approach, but I cannot judge or reveal the solution.";
        }
        if (text.includes("enjoy") ||
            text.includes("fun")) {
            return "Coding can be fun! Take one clear step at a time.";
        }
        if (text.includes("opponent") ||
            text.includes("battle")) {
            return "Your opponent might be faster, but steady logic wins the round!";
        }
        return "I'm listening, buddy. What would you like to say about your coding session?";
    }

    function initializeRecognition() {
        const Recognition = window.SpeechRecognition ||
            window.webkitSpeechRecognition;
        if (!Recognition) {
            micButton.disabled = true;
            micButton.title = "Speech recognition is not supported in this browser.";
            return;
        }
        recognitionSupported = true;

        recognition = new Recognition();
        recognition.continuous = false;
        recognition.interimResults = false;
        recognition.lang = "en-US";

        recognition.onstart = function () {
            recognitionStarting = true;
            micButton.textContent = "Listening...";
            if (mascot) {
                mascot.classList.add("codecat-listening");
            }
        };
        recognition.onresult = function (event) {
            const transcript = event.results[0][0].transcript;
            say(intentResponse(transcript));
        };
        recognition.onerror = function () {
            say("Microphone listening stopped. Text mode is still available.");
        };
        recognition.onend = function () {
            recognitionStarting = false;
            micButton.textContent = "Push to Talk";
            if (mascot) {
                mascot.classList.remove("codecat-listening");
            }
        };

        micButton.disabled = mode !== "voice";
    }

    function resetIdleTimer() {
        if (!widget.isConnected) {
            return;
        }
        window.clearTimeout(idleTimer);
        idleTimer = window.setTimeout(function () {
            if (!speaking && idleConversationCount < 3) {
                idleConversationCount += 1;
                const prompts = [
                    "Hey buddy! How are you?",
                    "Is your code working or not?",
                    "How is your logic building going?",
                    "Meow! Stay focused!"
                ];
                say(prompts[Math.floor(Math.random() * prompts.length)]);
            }
        }, 90000);
    }

    enableButton.addEventListener("click", function () {
        mode = "voice";
        modeSelect.value = "voice";
        enableButton.textContent = "Voice Enabled";
        micButton.disabled = !recognitionSupported;
        say("Hey buddy! How are you?");
        resetIdleTimer();
    });

    muteButton.addEventListener("click", function () {
        muted = !muted;
        muteButton.setAttribute("aria-pressed", String(muted));
        muteButton.textContent = muted ? "Unmute" : "Mute";
        if (muted) {
            stopSpeaking();
            setMessage("Voice muted. Text messages are still available.");
        }
    });

    modeSelect.addEventListener("change", function () {
        mode = modeSelect.value;
        if (mode === "text") {
            stopSpeaking();
            micButton.disabled = true;
            stopRecognition();
            setMessage("Text-only mode is active.");
        } else {
            micButton.disabled = !recognitionSupported;
            say("Voice and text mode is ready!");
        }
    });

    volumeInput.addEventListener("input", function () {
        volume = Number(volumeInput.value);
        if (volume === 0) {
            stopSpeaking();
        }
    });

    micButton.addEventListener("pointerdown", function (event) {
        event.preventDefault();
        if (!recognition || mode !== "voice" || recognitionStarting) {
            return;
        }
        if (micButton.setPointerCapture) {
            try {
                micButton.setPointerCapture(event.pointerId);
            } catch (error) {
                return;
            }
        }
        try {
            recognition.start();
        } catch (error) {
            return;
        }
    });
    micButton.addEventListener("pointerup", function () {
        stopRecognition();
    });
    micButton.addEventListener("pointercancel", function () {
        stopRecognition();
    });
    micButton.addEventListener("keydown", function (event) {
        if (event.key !== " " && event.key !== "Enter") {
            return;
        }
        event.preventDefault();
        if (!recognition || mode !== "voice" || recognitionStarting) {
            return;
        }
        try {
            recognition.start();
        } catch (error) {
            return;
        }
    });
    micButton.addEventListener("keyup", function (event) {
        if (event.key === " " || event.key === "Enter") {
            event.preventDefault();
            stopRecognition();
        }
    });

    silenceButton.addEventListener("click", function () {
        stopRecognition();
        stopSpeaking();
        setMessage("Okay buddy, staying quiet!");
    });

    const editor = widget.closest("main").querySelector("textarea");
    if (editor) {
        editor.addEventListener("input", resetIdleTimer);
    }
    document.addEventListener("mousemove", resetIdleTimer);
    document.addEventListener("keydown", resetIdleTimer);

    initializeRecognition();
    resetIdleTimer();

    window.CodeCat = {
        say: say,
        stop: function () {
            stopRecognition();
            stopSpeaking();
        },
        reactCodingStarted: function () {
            say("Hey buddy! How are you?");
        },
        reactWrongAnswer: function () {
            say("No worries! Check the logic and try once more.");
        },
        reactAccepted: function () {
            say("You did it, programmer! Accepted, meow!");
        },
        reactLowTime: function () {
            if (!lowTimeWarned) {
                lowTimeWarned = true;
                say("Your time is running low. Stay focused!");
            }
        },
        reactBattleComplete: function (winnerSide) {
            const heading = document.querySelector("[data-player-side]");
            const playerSide = heading ? heading.getAttribute("data-player-side") : "";
            if (winnerSide === "Draw") {
                say("It is a draw! Great teamwork and logic.");
            } else if (winnerSide === playerSide) {
                say("Congratulations! You won the battle!");
            } else {
                say("Motivating meow! You gave it a great try.");
            }
        }
    };

    window.addEventListener("pagehide", window.CodeCat.stop);
    window.addEventListener("beforeunload", window.CodeCat.stop);

    const battleSubmission = document.getElementById("battle-submission-status");
    if (battleSubmission) {
        const observer = new MutationObserver(function () {
            const text = battleSubmission.textContent || "";
            if (text.includes("Status: Accepted")) {
                window.CodeCat.reactAccepted();
            } else if (text.includes("Wrong Answer") ||
                       text.includes("Syntax Error") ||
                       text.includes("Runtime Error") ||
                       text.includes("Time Limit Exceeded")) {
                window.CodeCat.reactWrongAnswer();
            }
        });
        observer.observe(battleSubmission, {
            childList: true,
            characterData: true,
            subtree: true
        });
    }

    const selfSubmission = document.querySelector(
        "h2 + p strong"
    );
    const submissionSection = Array.from(document.querySelectorAll("h2"))
        .find(function (heading) {
            return heading.textContent.trim() === "Submission Result";
        });
    if (submissionSection) {
        const sectionText = submissionSection.parentElement.textContent || "";
        if (sectionText.includes("Accepted")) {
            window.CodeCat.reactAccepted();
        } else if (sectionText.includes("Wrong Answer") ||
                   sectionText.includes("Syntax Error") ||
                   sectionText.includes("Runtime Error") ||
                   sectionText.includes("Time Limit Exceeded")) {
            window.CodeCat.reactWrongAnswer();
        }
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeCodeCat);
} else {
    initializeCodeCat();
}
