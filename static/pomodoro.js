/* StudyPilot AI v2 Pomodoro Focus Timer script */

document.addEventListener("DOMContentLoaded", function () {
    
    // Web Audio Synthesizer for alerts
    function playBuzzer(type) {
        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            if (!AudioContext) return;
            
            const ctx = new AudioContext();
            
            if (type === "complete") {
                // Play double high beep
                playTone(ctx, 880, 0.15, 0.2);
                setTimeout(() => playTone(ctx, 880, 0.3, 0.2), 200);
            } else if (type === "click") {
                // Play soft click
                playTone(ctx, 400, 0.05, 0.05);
            }
        } catch (e) {
            console.warn("Web Audio Context blocked or not supported:", e);
        }
    }
    
    function playTone(ctx, freq, duration, volume) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        
        osc.connect(gain);
        gain.connect(ctx.destination);
        
        osc.type = "sine";
        osc.frequency.value = freq;
        
        gain.gain.setValueAtTime(0, ctx.currentTime);
        gain.gain.linearRampToValueAtTime(volume, ctx.currentTime + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + duration);
        
        osc.start(ctx.currentTime);
        osc.stop(ctx.currentTime + duration);
    }

    // Pomodoro Timer State
    let timerInterval = null;
    let isRunning = false;
    let currentMode = "work"; // "work" or "break"
    let timeLeft = 25 * 60; // 25 minutes in seconds

    // DOM Elements
    const pomClock = document.getElementById("pomodoroClock");
    const pomState = document.getElementById("pomodoroState");
    const btnStart = document.getElementById("btnPomodoroStart");
    const btnPause = document.getElementById("btnPomodoroPause");
    const btnReset = document.getElementById("btnPomodoroReset");
    const btnWorkMode = document.getElementById("btnModeWork");
    const btnBreakMode = document.getElementById("btnModeBreak");

    function updateDisplay() {
        const minutes = Math.floor(timeLeft / 60);
        const seconds = timeLeft % 60;
        const formatted = `${minutes.toString().padStart(2, '0')}:${seconds.toString().padStart(2, '0')}`;
        
        if (pomClock) pomClock.innerText = formatted;
        
        // Also update tab title with timer if running
        if (isRunning) {
            document.title = `(${formatted}) StudyPilot Focus`;
        } else {
            document.title = "StudyPilot AI v2";
        }
    }

    function toggleMode(mode) {
        currentMode = mode;
        stopPomodoro();
        
        if (mode === "work") {
            timeLeft = 25 * 60;
            if (pomState) {
                pomState.innerText = "WORK SESSION";
                pomState.className = "badge bg-danger";
            }
            if (btnWorkMode) btnWorkMode.classList.add("active");
            if (btnBreakMode) btnBreakMode.classList.remove("active");
        } else {
            timeLeft = 5 * 60;
            if (pomState) {
                pomState.innerText = "SHORT BREAK";
                pomState.className = "badge bg-success";
            }
            if (btnWorkMode) btnWorkMode.classList.remove("active");
            if (btnBreakMode) btnBreakMode.classList.add("active");
        }
        
        updateDisplay();
    }

    function startPomodoro() {
        if (isRunning) return;
        
        playBuzzer("click");
        isRunning = true;
        
        if (btnStart) btnStart.classList.add("d-none");
        if (btnPause) btnPause.classList.remove("d-none");

        timerInterval = setInterval(function () {
            if (timeLeft > 0) {
                timeLeft--;
                updateDisplay();
            } else {
                // Timer finished!
                playBuzzer("complete");
                
                if (currentMode === "work") {
                    alert("Pomodoro Work Block completed! Take a well-deserved short break.");
                    toggleMode("break");
                } else {
                    alert("Break over! Time to focus and start another study session.");
                    toggleMode("work");
                }
            }
        }, 1000);
    }

    function stopPomodoro() {
        isRunning = false;
        if (timerInterval) {
            clearInterval(timerInterval);
            timerInterval = null;
        }
        if (btnStart) btnStart.classList.remove("d-none");
        if (btnPause) btnPause.classList.add("d-none");
        document.title = "StudyPilot AI v2";
    }

    // Event Listeners
    if (btnStart) {
        btnStart.addEventListener("click", startPomodoro);
        btnPause.addEventListener("click", function() {
            playBuzzer("click");
            stopPomodoro();
        });
        btnReset.addEventListener("click", function () {
            playBuzzer("click");
            stopPomodoro();
            toggleMode(currentMode); // Reset time to current mode default
        });
        
        btnWorkMode.addEventListener("click", function () {
            playBuzzer("click");
            toggleMode("work");
        });
        btnBreakMode.addEventListener("click", function () {
            playBuzzer("click");
            toggleMode("break");
        });
    }
    
    // Initial display
    updateDisplay();
});
