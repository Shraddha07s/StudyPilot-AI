/* StudyPilot AI v2 JavaScript Functions */

document.addEventListener("DOMContentLoaded", function () {
    
    // ==========================================
    // 1. LIGHT / DARK THEME TOGGLE
    // ==========================================
    const themeSwitch = document.getElementById("themeSwitch");
    const htmlElement = document.documentElement;

    // Load saved theme
    const savedTheme = localStorage.getItem("theme") || "dark";
    htmlElement.setAttribute("data-theme", savedTheme);
    if (themeSwitch) {
        themeSwitch.checked = (savedTheme === "dark");
        themeSwitch.addEventListener("change", function () {
            const newTheme = this.checked ? "dark" : "light";
            htmlElement.setAttribute("data-theme", newTheme);
            localStorage.setItem("theme", newTheme);
        });
    }

    // ==========================================
    // 2. ACTIVE STUDY TRACKER RUNTIME
    // ==========================================
    let studyTimerInterval = null;
    let secondsElapsed = 0;

    // Elements
    const dashIdle = document.getElementById("activeSessionIdle");
    const dashRunning = document.getElementById("activeSessionRunning");
    const dashSub = document.getElementById("activeSessionSubject");
    const dashTimer = document.getElementById("activeSessionTimer");
    const dashEndBtn = document.getElementById("btnDashboardEndSession");

    const trackSetup = document.getElementById("sessionSetupContainer");
    const trackRunning = document.getElementById("sessionRunningContainer");
    const trackSub = document.getElementById("runningSubjectDisplay");
    const trackTimer = document.getElementById("trackerTimerDisplay");
    const trackStartBtn = document.getElementById("btnStartTracker");
    const trackEndBtn = document.getElementById("btnEndTracker");
    const trackSubSelect = document.getElementById("trackerSubjectSelect");

    // Modal elements
    const dashboardEndModalEl = document.getElementById("dashboardEndSessionModal");
    const trackerEndModalEl = document.getElementById("trackerEndSessionModal");
    let dashboardEndModal = dashboardEndModalEl ? new bootstrap.Modal(dashboardEndModalEl) : null;
    let trackerEndModal = trackerEndModalEl ? new bootstrap.Modal(trackerEndModalEl) : null;

    const dashDurationDisplay = document.getElementById("dashboardSessionDurationDisplay");
    const trackDurationDisplay = document.getElementById("trackerSessionDurationDisplay");
    const btnConfirmDashboardEnd = document.getElementById("btnConfirmDashboardEnd");
    const btnConfirmTrackerEnd = document.getElementById("btnConfirmTrackerEnd");

    function formatTime(totalSeconds) {
        const hrs = Math.floor(totalSeconds / 3600);
        const mins = Math.floor((totalSeconds % 3600) / 60);
        const secs = totalSeconds % 60;
        return [
            hrs.toString().padStart(2, '0'),
            mins.toString().padStart(2, '0'),
            secs.toString().padStart(2, '0')
        ].join(':');
    }

    function startTimerTicker(initialSeconds) {
        secondsElapsed = initialSeconds;
        
        // Update display immediately
        updateTimerDisplays();

        if (studyTimerInterval) clearInterval(studyTimerInterval);
        studyTimerInterval = setInterval(function () {
            secondsElapsed++;
            updateTimerDisplays();
        }, 1000);
    }

    function updateTimerDisplays() {
        const formatted = formatTime(secondsElapsed);
        if (dashTimer) dashTimer.innerText = formatted;
        if (trackTimer) trackTimer.innerText = formatted;
    }

    function stopTimerTicker() {
        if (studyTimerInterval) {
            clearInterval(studyTimerInterval);
            studyTimerInterval = null;
        }
    }

    // Check if a session is currently running on the server
    function checkActiveSession() {
        fetch("/tracker/status")
            .then(res => res.json())
            .then(data => {
                if (data.active) {
                    // Update state variables
                    secondsElapsed = data.elapsed;
                    
                    // Show running UI
                    if (dashIdle) dashIdle.classList.add("d-none");
                    if (dashRunning) dashRunning.classList.remove("d-none");
                    if (dashSub) dashSub.innerText = data.subject_name;

                    if (trackSetup) trackSetup.classList.add("d-none");
                    if (trackRunning) trackRunning.classList.remove("d-none");
                    if (trackSub) trackSub.innerText = data.subject_name;

                    // Start counter interval
                    startTimerTicker(data.elapsed);
                } else {
                    // Show idle UI
                    if (dashIdle) dashIdle.classList.remove("d-none");
                    if (dashRunning) dashRunning.classList.add("d-none");

                    if (trackSetup) trackSetup.classList.remove("d-none");
                    if (trackRunning) trackRunning.classList.add("d-none");
                    
                    stopTimerTicker();
                }
            })
            .catch(err => console.error("Error checking study tracker status:", err));
    }

    // Initialize session check
    if (dashIdle || trackSetup) {
        checkActiveSession();
    }

    // Click: Start Study Session (from Tracker Page)
    if (trackStartBtn) {
        trackStartBtn.addEventListener("click", function () {
            const subjectId = trackSubSelect.value;
            if (!subjectId) {
                alert("Please select a subject first!");
                return;
            }

            const formData = new FormData();
            formData.append("subject_id", subjectId);

            fetch("/tracker/start", {
                method: "POST",
                body: formData
            })
            .then(res => res.json())
            .then(data => {
                if (data.success) {
                    checkActiveSession(); // Sync visual cards
                } else {
                    alert("Error: " + data.message);
                }
            })
            .catch(err => console.error("Error starting tracker:", err));
        });
    }

    // Trigger End Session modal
    function openEndSessionModal(durationSec, type) {
        stopTimerTicker();
        const durationMin = Math.round(durationSec / 60);
        
        if (type === "dashboard" && dashboardEndModal) {
            dashDurationDisplay.innerText = `${durationMin} Minutes Studied`;
            dashboardEndModal.show();
        } else if (type === "tracker" && trackerEndModal) {
            trackDurationDisplay.innerText = `${durationMin} Minutes Studied`;
            trackerEndModal.show();
        }
    }

    if (dashEndBtn) {
        dashEndBtn.addEventListener("click", function () {
            openEndSessionModal(secondsElapsed, "dashboard");
        });
    }

    if (trackEndBtn) {
        trackEndBtn.addEventListener("click", function () {
            openEndSessionModal(secondsElapsed, "tracker");
        });
    }

    // Confirm session save & submit
    function submitEndSession(notesText) {
        const formData = new FormData();
        formData.append("notes", notesText);

        fetch("/tracker/end", {
            method: "POST",
            body: formData
        })
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                window.location.reload(); // Reload to log streak increment and achievements
            } else {
                alert("Error saving study session: " + data.message);
            }
        })
        .catch(err => console.error("Error ending study session:", err));
    }

    if (btnConfirmDashboardEnd) {
        btnConfirmDashboardEnd.addEventListener("click", function () {
            const notes = document.getElementById("dashboardSessionNotes").value;
            submitEndSession(notes);
        });
    }

    if (btnConfirmTrackerEnd) {
        btnConfirmTrackerEnd.addEventListener("click", function () {
            const notes = document.getElementById("trackerSessionNotes").value;
            submitEndSession(notes);
        });
    }


    // ==========================================
    // 3. FLOATING AI COACH CHAT ASSISTANT
    // ==========================================
    const aiChatToggle = document.getElementById("aiChatToggle");
    const aiChatWindow = document.getElementById("aiChatWindow");
    const aiChatClose = document.getElementById("aiChatClose");
    const aiChatForm = document.getElementById("aiChatForm");
    const aiChatInput = document.getElementById("aiChatInput");
    const aiChatMessages = document.getElementById("aiChatMessages");

    if (aiChatToggle) {
        // Expand/Collapse Chat Window
        aiChatToggle.addEventListener("click", function () {
            aiChatWindow.classList.toggle("d-none");
            scrollToBottom();
        });

        aiChatClose.addEventListener("click", function () {
            aiChatWindow.classList.add("d-none");
        });

        // Submit form
        aiChatForm.addEventListener("submit", function (e) {
            e.preventDefault();
            const query = aiChatInput.value.trim();
            if (!query) return;

            // 1. Append User Message
            appendMessage(query, "user-message");
            aiChatInput.value = "";
            scrollToBottom();

            // 2. Append Typing Indicator
            const typingId = appendTypingIndicator();
            scrollToBottom();

            // 3. Post to AI backend
            fetch("/ai/chat", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({ message: query })
            })
            .then(res => res.json())
            .then(data => {
                // Remove typing indicator
                const typingNode = document.getElementById(typingId);
                if (typingNode) typingNode.remove();

                // Append assistant message
                appendMessage(data.reply, "assistant-message");
                scrollToBottom();
            })
            .catch(err => {
                const typingNode = document.getElementById(typingId);
                if (typingNode) typingNode.remove();
                appendMessage("Sorry, I encountered an error connecting to my database. Please try again.", "assistant-message");
                scrollToBottom();
                console.error("AI Assistant Error:", err);
            });
        });
    }

    function appendMessage(text, className) {
        const div = document.createElement("div");
        div.classList.add("ai-message", className);
        div.innerHTML = text;
        aiChatMessages.appendChild(div);
    }

    function appendTypingIndicator() {
        const id = "typing_" + Date.now();
        const div = document.createElement("div");
        div.classList.add("ai-message", "assistant-message");
        div.setAttribute("id", id);
        div.innerHTML = `<span class="animate-pulse"><i class="fa-solid fa-ellipsis fa-bounce"></i> Coach is analyzing...</span>`;
        aiChatMessages.appendChild(div);
        return id;
    }

    function scrollToBottom() {
        if (aiChatMessages) {
            aiChatMessages.scrollTop = aiChatMessages.scrollHeight;
        }
    }
});
