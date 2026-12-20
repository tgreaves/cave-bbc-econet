// Cave-Plus Web Client v1.6 - Auto-scroll after disk activity
class CaveGame {
    constructor() {
        this.ws = null;
        this.playerName = '';
        this.password = '';
        this.commandHistory = [];
        this.historyIndex = -1;
        
        // Rope holding state (for portcullis)
        this.holdingRope = false;
        
        // Single key mode (for FORCE Magic/Strength choice)
        this.singleKeyMode = false;
        
        // Login state
        this.loginState = 'name'; // 'name' or 'password'
        this.currentInput = '';
        this.loginInputEnabled = true; // Flag to disable login input temporarily
        
        // CRT filter state (load from localStorage, default to ON)
        const savedFilter = localStorage.getItem('crtFilter');
        this.crtFilterEnabled = savedFilter === null ? true : savedFilter === 'true';
        
        // Sound state (load from localStorage, default to ON)
        const savedSound = localStorage.getItem('soundEnabled');
        this.soundEnabled = savedSound === null ? true : savedSound === 'true';
        
        // Audio context for BBC Micro beep simulation
        this.audioContext = null;
        
        // Preloaded audio buffers for disk sounds
        this.audioBuffers = {
            seek: null,
            step: null
        };
        
        // Disk activity state - queue messages during disk operations
        this.diskActivityInProgress = false;
        this.messageQueue = [];
        
        this.initElements();
        this.initEventListeners();
        this.applyCRTFilter();
        this.applySoundState();
        // Note: preloadSounds() is called on first keypress (user interaction required)
        this.startIntro();
    }

    // The original loading sequence (static/js/intro.js), then the login screen
    async startIntro() {
        if (this.introRunning) return;
        this.introRunning = true;
        try {
            await this.runIntro();
        } finally {
            this.introRunning = false;
        }
    }

    async runIntro() {
        const introScreen = document.getElementById('intro-screen');
        const canvas = document.getElementById('intro-canvas');
        this.loginInputEnabled = false;
        let outcome = 'fallback';
        if (window.CaveIntro && introScreen && canvas) {
            this.loginScreen.classList.remove('active');
            this.gameScreen.classList.remove('active');
            introScreen.classList.add('active');
            let licensee;
            let version = '';
            try {
                const config = await (await fetch('/api/config')).json();
                licensee = config.intro_licensee;
                version = config.version || '';
            } catch (e) {
                console.error('Failed to fetch config:', e);
            }
            // CAVE's login screen ends the sequence; this connects it to the server
            const session = {
                // Under CAVE's header, in its colours (red, white, green): not in the original
                credit: ['\x81Modern\x87(C)\x82Tristan Greaves 2026', `\x81Version ${version}`],
                exists: async (name) => {
                    try {
                        return (await (await fetch(`/api/name-check/${encodeURIComponent(name)}`)).json()).exists;
                    } catch (e) {
                        return false;
                    }
                },
                logIn: (name, password) => this.logIn(name, password),
            };
            try {
                outcome = await window.CaveIntro.play(canvas, { licensee, soundEnabled: () => this.soundEnabled, session,
                                                                skipHint: document.getElementById('skip-hint') });
            } catch (e) {
                console.error('Loading sequence failed:', e);
            }
            introScreen.classList.remove('active');
        }
        if (outcome === 'bye') return this.runIntro();   // logged off with the entrance blocked: log on again
        if (outcome === 'game') return this.enterGame();
        if (outcome === 'quit') return this.showGoing();  // QUIT as a name: *GOING
        // Without the loading sequence: the plain login screen
        this.loginState = 'name';
        this.currentInput = '';
        this.playerName = '';
        this.password = '';
        this.updateLoginDisplay();
        this.loginInputEnabled = true;
        this.showLogin();
    }

    // CAVE's login (static/js/intro.js) asks the server: resolves
    // { ok, newPlayer } on 'welcome', or { code, message } on 'error'. What
    // the server sends after the welcome waits for enterGame().
    logIn(name, password) {
        this.playerName = name;
        this.password = password;
        this.loginBuffer = [];
        this.loginAnswered = false;
        this.closedAtLogin = false;
        return new Promise((resolve) => {
            this.loginResolve = resolve;
            this.connect();
        });
    }

    finishLogin(result) {
        this.loginAnswered = true;
        if (!result.ok) this.loginBuffer = null;
        const resolve = this.loginResolve;
        this.loginResolve = null;
        if (resolve) resolve(result);
    }

    // CAVE's line 630: the game screen takes over, and what the server sent
    // meanwhile is handled in order (anything arriving meanwhile joins it)
    async enterGame() {
        this.startDrunkPasses();
        const buffer = this.loginBuffer || [];
        while (buffer.length) await this.handleMessage(buffer.shift());
        this.loginBuffer = null;
        if (this.closedAtLogin || !this.inGame) {
            this.inGame = true;
            this.endSession();
        }
    }

    // The session is over (QUIT, or the connection went): GOING, once
    endSession() {
        if (!this.inGame) return;
        this.inGame = false;
        this.showGoing();
    }
    
    initElements() {
        // Screens
        this.loginScreen = document.getElementById('login-screen');
        this.gameScreen = document.getElementById('game-screen');
        
        // Login
        this.loginDisplay = document.getElementById('login-display');
        this.nameInputSpan = document.getElementById('name-input');
        
        // Game UI - status area + scrolling message area with inline prompt
        this.statusMessagesElement = document.getElementById('status-messages');
        this.messageLog = document.getElementById('message-log');
        this.promptElement = document.getElementById('prompt');
        this.commandDisplay = document.getElementById('command-display');
        this.commandInput = document.getElementById('command-input');
        
        // CRT toggle button
        this.crtToggle = document.getElementById('crt-toggle');
        
        // Sound toggle button
        this.soundToggle = document.getElementById('sound-toggle');
        
        // Map button
        this.mapButton = document.getElementById('map-button');
        this.mapWindow = null; // Reference to map window
        
        // Player state (tracked internally)
        this.playerData = {
            name: '',
            rank: '',
            stamina: 0,
            max_stamina: 0,
            score: 0,
            inventory: [],
            room_id: 1
        };
        
        // Status messages array
        this.statusMessages = [];
        this.maxStatusMessages = 6; // Max 6 lines in status area
    }
    
    initEventListeners() {
        // CRT filter toggle
        if (this.crtToggle) {
            console.log('CRT toggle button found, adding listener');
            this.crtToggle.addEventListener('click', () => {
                console.log('CRT toggle clicked');
                this.toggleCRTFilter();
            });
        } else {
            console.error('CRT toggle button not found!');
        }
        
        // Sound toggle
        if (this.soundToggle) {
            console.log('Sound toggle button found, adding listener');
            this.soundToggle.addEventListener('click', () => {
                console.log('Sound toggle clicked');
                this.toggleSound();
            });
        } else {
            console.error('Sound toggle button not found!');
        }
        
        // Map button
        if (this.mapButton) {
            console.log('Map button found, adding listener');
            this.mapButton.addEventListener('click', () => {
                console.log('Map button clicked');
                this.openMap();
            });
        } else {
            console.error('Map button not found!');
        }
        
        // Keyboard input for login
        document.addEventListener('keydown', (e) => {
            if (this.loginScreen.classList.contains('active')) {
                this.handleLoginKey(e);
            }
        });
        
        // Command input - hidden field captures keystrokes
        this.commandInput.addEventListener('input', (e) => {
            // Don't update display in single key mode
            if (this.singleKeyMode) {
                return;
            }
            
            // CAVE's rules for what can be typed (PROCS for a command, FNK for a message)
            const typed = this.commandInput.value;
            const adminCommand = this.isAdmin && /^(ROOM|SETSCORE) /i.test(typed);   // not CAVE's: digits and spaces allowed
            const kept = this.inputMode === 'text' ? CaveGame.fnkCase(typed, this.textMax)
                : adminCommand ? typed.toUpperCase() : CaveGame.caveCase(typed);
            // VDU7 for what's refused; FNK refuses a letter past its limit silently (4350)
            const quietly = this.inputMode === 'text' && Array.from(typed).every((ch) => ch >= ' ');
            if (kept.length < typed.length && !quietly) this.playBeep(1);
            this.commandInput.value = kept;
            this.commandDisplay.textContent = kept;
        });
        
        this.commandInput.addEventListener('keydown', (e) => {
            if (e.ctrlKey && e.key.toLowerCase() !== 'u' || e.altKey || e.metaKey) return;
            // Drunk (FNG, 1440-1450): the key may come out as another letter, or not at all
            if (e.isTrusted && this.vodkaLevel() > 1 && (e.key.length === 1 || ['Enter', 'Backspace'].includes(e.key) || e.ctrlKey)) {
                const key = this.drunkKey(e.ctrlKey ? 'CTRL-U' : e.key);
                if (key !== e.key && !(e.ctrlKey && key === 'CTRL-U')) {
                    e.preventDefault();
                    if (key) this.typeKey(key);
                    return;
                }
            }
            // 3730 REPEATUNTILFNG=CHR$13: holding the rope, only RETURN does anything
            if (this.holdingRope) {
                e.preventDefault();
                if (e.key === 'Enter') this.sendCommand();
                return;
            }
            // Handle single key mode (for FORCE Magic/Strength choice)
            if (this.singleKeyMode && (e.key.length === 1 || e.key === 'Enter') && !e.ctrlKey && !e.altKey && !e.metaKey) {
                e.preventDefault();
                console.log('Single key mode: sending key', e.key);
                // Send single character immediately
                this.ws.send(JSON.stringify({
                    type: 'command',
                    command: e.key === 'Enter' ? '' : e.key.toUpperCase()
                }));
                this.awaitPrompt();
                // Clear single key mode
                this.singleKeyMode = false;
                // Show prompt again
                this.promptElement.style.display = 'inline';
                this.commandDisplay.style.display = 'inline';
                const cursor = this.messageLog.querySelector('.cursor');
                if (cursor) cursor.style.display = 'inline';
                return;
            }
            
            // CTRL-U: start again (" - OH FORGET IT!!", or FNK's "- FORGET THAT!")
            if (e.ctrlKey && e.key.toLowerCase() === 'u') {
                e.preventDefault();
                if (this.inputMode === 'text') {
                    this.addMessage(`${this.commandInput.value}- FORGET THAT!`, 'normal');
                    this.playBeep(1);                           // 4360: CHR$21 is below 32 too
                } else {
                    this.addMessage(`${this.promptElement.textContent}${this.commandInput.value} - OH FORGET IT!!`, 'normal');
                }
                this.commandInput.value = '';
                this.commandDisplay.textContent = '';
                return;
            }
            // DELETE with nothing to delete: the bell
            if (e.key === 'Backspace' && !this.commandInput.value) {
                e.preventDefault();
                this.playBeep(1);
                return;
            }
            if (e.key === 'Enter') {
                e.preventDefault();
                this.sendCommand();
            } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === 'Tab') {
                e.preventDefault();                             // not a letter: VDU7 (1980, 4360)
                this.playBeep(1);
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                this.navigateHistory(-1);
            } else if (e.key === 'ArrowDown') {
                e.preventDefault();
                this.navigateHistory(1);
            }
        });
        
        // Keep focus on hidden input when game screen is active
        this.gameScreen.addEventListener('click', () => {
            if (this.gameScreen.classList.contains('active')) {
                this.commandInput.focus();
            }
        });
    }
    
    handleLoginKey(e) {
        // Initialize AudioContext on first keypress (user interaction)
        if (!this.audioContext) {
            try {
                this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
                console.log('🔊 AudioContext initialized on first keypress');
                // Resume if suspended
                if (this.audioContext.state === 'suspended') {
                    this.audioContext.resume();
                }
                // Now preload sounds with the active context
                this.preloadSounds();
            } catch (e) {
                console.error('Failed to initialize AudioContext:', e);
            }
        }
        
        // Check if login input is enabled
        if (!this.loginInputEnabled) {
            return;
        }
        
        if (e.key === 'Enter') {
            e.preventDefault();
            if (this.loginState === 'name') {
                if (this.currentInput.length >= 2) {
                    // Apply BBC Micro FNB function: uppercase, letters only
                    this.playerName = this.currentInput.toUpperCase().replace(/[^A-Z]/g, '');
                    if (this.playerName.length < 2) {
                        // After filtering, name is too short
                        this.currentInput = '';
                        this.updateLoginDisplay();
                        return;
                    }
                    this.currentInput = '';
                    this.loginState = 'password';
                    this.updateLoginDisplay();
                }
            } else if (this.loginState === 'password') {
                if (this.currentInput.length >= 4) {
                    this.password = this.currentInput;
                    this.connect();
                } else {
                    this.showLoginError('That is too short !');
                }
            }
        } else if (e.key === 'Backspace') {
            e.preventDefault();
            this.currentInput = this.currentInput.slice(0, -1);
            this.updateLoginDisplay();
        } else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey) {
            e.preventDefault();
            if (this.loginState === 'name' && this.currentInput.length < 20) {
                this.currentInput += e.key;
            } else if (this.loginState === 'password' && this.currentInput.length < 20) {
                this.currentInput += e.key;
            }
            this.updateLoginDisplay();
        }
    }
    
    updateLoginDisplay() {
        if (this.loginState === 'name') {
            this.loginDisplay.innerHTML = `<span class="double-height" style="color: #ffff00;">CAVE-PLUS</span><span style="color: #ffffff;">(C) XOB 1988 </span><span class="double-height" style="color: #ffffff;">Version 1.00</span>

<span class="double-height" style="color: #ffff00;">From CAVE</span><span style="color: #ffffff;">(C) GJL WOTWECP 1985</span>
<span style="color: #ffffff;">Modern (C) Tristan Greaves 2026 - Version 1.2.0</span>


<span style="color: #ffffff;">Please enter your name : ${this.currentInput}<span class="cursor">_</span></span>`;
        } else if (this.loginState === 'password') {
            // Password is NOT shown (VDU21 disabled output in original)
            this.loginDisplay.innerHTML = `<span class="double-height" style="color: #ffff00;">CAVE-PLUS</span><span style="color: #ffffff;">(C) XOB 1988 </span><span class="double-height" style="color: #ffffff;">Version 1.00</span>

<span class="double-height" style="color: #ffff00;">From CAVE</span><span style="color: #ffffff;">(C) GJL WOTWECP 1985</span>
<span style="color: #ffffff;">Modern (C) Tristan Greaves 2026 - Version 1.2.0</span>


<span style="color: #ffffff;">Please enter your name : ${this.playerName}</span>

<span style="color: #ffffff;">Enter your password ${this.playerName} : <span class="cursor">_</span></span>`;
        }
    }
    
    showLoginError(message) {
        this.loginDisplay.innerHTML = `<span class="double-height" style="color: #ffff00;">CAVE-PLUS</span><span style="color: #ffffff;">(C) XOB 1988 </span><span class="double-height" style="color: #ffffff;">Version 1.00</span>

<span class="double-height" style="color: #ffff00;">From CAVE</span><span style="color: #ffffff;">(C) GJL WOTWECP 1985</span>
<span style="color: #ffffff;">Modern (C) Tristan Greaves 2026 - Version 1.2.0</span>


<span style="color: #ffffff;">Please enter your name : ${this.playerName}</span>

<span style="color: #ffffff;">Enter your password ${this.playerName} : </span>

<span style="color: #ffffff;">${message}</span>

<span style="color: #ffffff;">Enter your password ${this.playerName} : <span class="cursor">_</span></span>`;
        this.currentInput = '';
    }
    
    connect() {
        // Disable login input during connection
        this.loginInputEnabled = false;
        
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/${encodeURIComponent(this.playerName)}`;
        
        // Don't show any messages - just connect silently like BBC Micro
        this.ws = new WebSocket(wsUrl);
        
        this.ws.onopen = () => {
            // Send password for authentication (silently)
            this.ws.send(JSON.stringify({
                password: this.password
            }));
        };
        
        this.ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (this.loginBuffer) {
                // Still on CAVE's login screen
                if (!this.loginAnswered && data.type === 'error') {
                    this.finishLogin({ ok: false, code: data.code, message: data.message, welcome: data.welcome });
                } else {
                    this.loginBuffer.push(data);
                    if (!this.loginAnswered && data.type === 'welcome') this.finishLogin({ ok: true, newPlayer: !!data.new_player });
                }
                return;
            }
            this.handleMessage(data);
        };
        
        this.ws.onerror = (error) => {
            console.error('WebSocket error:', error);
        };
        
        this.ws.onclose = () => {
            if (this.loginBuffer) {
                // Never answered: refused at the login, or never connected
                if (!this.loginAnswered) this.finishLogin({ ok: false, code: 'closed', message: 'Fail(F)' });
                else this.closedAtLogin = true;   // enterGame() will see it
                return;
            }
            // Show Going screen on disconnect
            setTimeout(() => this.endSession(), 500);
        };
    }
    
    async handleMessage(data) {
        // If disk activity is in progress and this isn't a disk_activity message, queue it
        if (this.diskActivityInProgress && data.type !== 'disk_activity') {
            console.log('🖴 Queuing message during disk activity:', data.type);
            this.messageQueue.push(data);
            return;
        }
        
        switch (data.type) {
            case 'disk_activity':
                // Play disk sounds and block until complete
                console.log('🖴 Disk activity started:', data.operation);
                this.diskActivityInProgress = true;
                
                // Hide prompt during disk activity
                this.promptElement.style.display = 'none';
                this.commandDisplay.style.display = 'none';
                const cursorDisk = this.messageLog.querySelector('.cursor');
                if (cursorDisk) cursorDisk.style.display = 'none';
                
                const operation = data.operation || 'read';
                await this.playDiskOperation(operation);
                this.diskActivityInProgress = false;
                console.log('🖴 Disk activity complete, processing', this.messageQueue.length, 'queued messages');
                
                // Process any queued messages
                while (this.messageQueue.length > 0) {
                    const queuedMessage = this.messageQueue.shift();
                    await this.handleMessage(queuedMessage);
                }
                
                // Show prompt after all queued messages are processed
                // BUT only if input hasn't been disabled (e.g., during QUIT/death)
                console.log('🖴 Disk activity done. Input disabled?', this.commandInput.disabled);
                if (!this.commandInput.disabled) {
                    console.log('   Re-showing prompt');
                    this.promptElement.style.display = 'inline';
                    this.commandDisplay.style.display = 'inline';
                    if (cursorDisk) cursorDisk.style.display = 'inline';
                } else {
                    console.log('   Keeping prompt hidden (input disabled)');
                }
                
                // Scroll to show the prompt
                this.messageLog.scrollTop = this.messageLog.scrollHeight;
                break;
            
            case 'clear_screen':
                // VDU26,12: the whole screen cleared
                while (this.messageLog.childNodes.length > 3) this.messageLog.removeChild(this.messageLog.firstChild);
                this.statusMessages = [];
                this.statusMessagesElement.textContent = '';
                break;
            
            case 'prompt':
                // The command is done: its output is on the screen, the prompt follows
                this.promptReady();
                break;

            case 'disable_input':
                // Disable command input (used during QUIT/death sequence)
                this.commandInput.disabled = true;
                this.commandInput.style.opacity = '0.5';
                // Hide the prompt line
                this.promptElement.style.display = 'none';
                this.commandDisplay.style.display = 'none';
                const cursor = this.messageLog.querySelector('.cursor');
                if (cursor) cursor.style.display = 'none';
                break;
            
            case 'disconnect':
                // Server is disconnecting us (QUIT command)
                // Show Going screen
                this.endSession();
                break;
            
            case 'player_update':
                // Update player data (vodka level, poison status, etc.)
                console.log('Received player_update:', data.player);
                if (data.player) {
                    this.updatePlayer(data.player);
                    console.log('Updated playerData:', this.playerData);
                }
                break;
                
            case 'error':
                // If still on login screen, show error there
                if (this.loginScreen.classList.contains('active')) {
                    this.loginDisplay.innerHTML = `<span style="color: #ffff00;">CAVE-PLUS</span> <span style="color: #ffffff;">(C) 2026</span>

<span style="color: #ffff00;">From CAVE</span> <span style="color: #ffffff;">(C)</span> <span style="color: #00ffff;">GJL WOTWECP</span> <span style="color: #ffffff;">1985</span>
<span style="color: #ffffff;">Modern (C) Tristan Greaves 2026 - Version 1.2.0</span>


<span style="color: #ff0000;">${data.message}</span>

<span style="color: #ffffff;">Press any key to try again...</span>`;
                    
                    // Reset login state
                    this.loginState = 'name';
                    this.currentInput = '';
                    this.playerName = '';
                    this.password = '';
                    
                    // Wait for keypress then reset
                    const resetLogin = (e) => {
                        document.removeEventListener('keydown', resetLogin);
                        this.loginInputEnabled = true;  // Re-enable input
                        this.updateLoginDisplay();
                    };
                    document.addEventListener('keydown', resetLogin);
                } else {
                    this.addMessage(data.message, 'error');
                }
                break;
                
            case 'welcome':
                this.isAdmin = !!data.admin;
                this.showGame();
                this.addMessage(data.message, 'system');
                // Show player list or "only caver" message
                if (data.player_list) {
                    this.addMessage(data.player_list, 'system');
                }
                this.updatePlayer(data.player);
                break;
                
            case 'room':
                // Pass creatures from data
                const roomData = {
                    ...data.room,
                    creatures: data.creatures || []
                };
                this.updateRoom(roomData);
                this.updatePlayer(data.player);
                break;
                
            case 'message':
                const text = data.text;
                const style = data.style || 'normal';
                const beeps = data.beeps || 0;
                
                // Play beep if specified (VDU7 simulation)
                if (beeps > 0) {
                    this.playBeep(beeps);
                }
                if (data.sound) this.playSound(data.sound);
                
                // ACTIVITY's prompt stays on the line, and the key joins it
                if (data.inline) {
                    this.addInlinePrompt(text);
                } else if (data.append) {
                    this.addInlinePrompt(text);
                    this.messageLog.insertBefore(document.createTextNode('\n'), this.promptElement);
                } else
                // Check if there's a separate status message (for commands like BURN, SHOOT, STAB)
                if (data.status_message) {
                    // Main message goes to main window
                    this.addMessage(text, style);
                    // Status message goes to status bar
                    this.addStatusMessage(data.status_message);
                } else if (style === 'combat' || style === 'death' || style === 'action') {
                    // Combat and important messages go to status area
                    this.addStatusMessage(text);
                } else {
                    // Other messages go to main scrolling log
                    this.addMessage(text, style);
                }
                
                // A second prompt: the next line follows FNK's rules, with no "*" in front
                if (data.input === 'text') {
                    this.inputMode = 'text';
                    this.textMax = data.max || 31;
                    this.normalPrompt = this.promptElement.textContent;
                    this.promptElement.textContent = '';
                }
                
                // Handle inline prompt (for FORCE command)
                if (data.inline_prompt) {
                    // Add inline prompt on same line (no newline)
                    this.addInlinePrompt(data.inline_prompt);
                }
                
                // Handle single key mode (for FORCE Magic/Strength choice)
                if (data.single_key) {
                    // Hide prompt and wait for single keypress
                    this.singleKeyMode = true;
                    this.promptElement.style.display = 'none';
                    this.commandDisplay.style.display = 'none';
                    const cursor = this.messageLog.querySelector('.cursor');
                    if (cursor) cursor.style.display = 'none';
                    // Clear any existing input and keep focus
                    this.commandInput.value = '';
                    this.commandInput.focus();
                }
                break;
                
            case 'inventory':
                // Update inventory count
                if (this.playerData) {
                    this.playerData.inventory = data.items || [];
                }
                break;
            
            case 'holding_rope':
                // Player is holding rope - disable normal input and wait for RETURN
                console.log('🪢 Holding rope - waiting for RETURN');
                this.holdingRope = true;
                
                // Hide the prompt while holding rope (only if in game screen)
                if (this.gameScreen.classList.contains('active')) {
                    this.promptElement.style.display = 'none';
                    this.commandDisplay.style.display = 'none';
                    const cursor = this.messageLog.querySelector('.cursor');
                    if (cursor) cursor.style.display = 'none';
                }
                break;
            
            case 'view_room':
                // VIEW command - display graphics of remote room
                console.log('🔮 Viewing remote room:', data.room_id);
                if (data.has_graphic && data.graphic_url) {
                    // Display graphic using same overlay as normal room display
                    const graphicsOverlay = document.getElementById('graphics-overlay');
                    const roomGraphic = document.getElementById('room-graphic');
                    
                    // Hide overlay first to prevent old image from flashing
                    graphicsOverlay.style.display = 'none';
                    
                    // Load new image and show when ready
                    roomGraphic.onload = () => {
                        graphicsOverlay.style.display = 'block';
                    };
                    roomGraphic.src = data.graphic_url;
                }
                break;
        }
    }
    
    updateRoom(room) {
        // The server builds the room's text as CAVE's PROCK printed it
        const desc = room.text || '';
        
        // Display room text (scrolls up)
        this.addMessage(desc, 'normal');
        
        // BBC Micro behavior: Display graphic as overlay on top of scrolled text
        const graphicsOverlay = document.getElementById('graphics-overlay');
        const roomGraphic = document.getElementById('room-graphic');
        
        if (room.has_graphic && room.graphic_url) {
            // Hide overlay first to prevent old image from flashing
            graphicsOverlay.style.display = 'none';
            
            // Load new image and show when ready
            roomGraphic.onload = () => {
                graphicsOverlay.style.display = 'block';
            };
            roomGraphic.src = room.graphic_url;
        } else {
            graphicsOverlay.style.display = 'none';
        }
        
        // Scroll to bottom to show prompt
        this.messageLog.scrollTop = this.messageLog.scrollHeight;
    }
    
    addArticle(name) {
        // Add 'A' or 'An' before a name based on first letter
        const vowels = 'AEIOU';
        const firstLetter = name[0].toUpperCase();
        const article = vowels.includes(firstLetter) ? 'An' : 'A';
        return `${article} ${name}`;
    }
    
    updatePlayer(player) {
        console.log('updatePlayer called with:', player);
        // Store player data internally (including vodka_level for drunk typing)
        this.playerData = {
            name: player.name,
            rank: player.rank,
            stamina: player.stamina,
            max_stamina: player.max_stamina,
            score: player.score,
            inventory: player.inventory,
            vodka_level: player.vodka_level || 1,
            vodkaAt: performance.now(),
            poisoned: player.poisoned || false,
            room_id: player.room_id || this.playerData.room_id || 1
        };
        console.log('playerData updated to:', this.playerData);
        
        // Update map if open
        this.updateMapPosition();
        
        // Update prompt based on rank (matching BBC Micro original)
        if (player.rank === 'Wizard') {
            this.promptElement.textContent = '____*';
        } else {
            this.promptElement.textContent = '*';
        }
    }
    
    addStatusMessage(text) {
        // Add message to status array
        this.statusMessages.push(text);
        
        // Keep only the last N messages (6 rows available)
        if (this.statusMessages.length > this.maxStatusMessages) {
            this.statusMessages.shift(); // Remove oldest
        }
        
        // Display all messages, 40 cells to a row
        const rows = this.statusMessages.flatMap((m) => m.split('\n')).flatMap((line) => CaveGame.wrap40(line));
        this.statusMessagesElement.innerHTML = rows.slice(-6).map((row) => CaveGame.teletextHtml(row)).join('\n');
        
        // Auto-scroll to bottom
        this.statusMessagesElement.scrollTop = this.statusMessagesElement.scrollHeight;
    }
    
    addMessage(text, style = 'normal') {
        // Get the prompt elements (they're at the end of messageLog)
        const promptSpan = document.getElementById('prompt');
        const commandDisplay = document.getElementById('command-display');
        const cursor = this.messageLog.querySelector('.cursor');
        
        // On first message, add padding to push content to bottom (BBC Micro style)
        if (!this.messageLog.querySelector('.top-spacer')) {
            const spacer = document.createElement('div');
            spacer.className = 'top-spacer';
            spacer.style.height = '100%'; // Will be reduced as content is added
            this.messageLog.insertBefore(spacer, this.messageLog.firstChild);
        }
        
        // Check if text contains HTML color markup (from Teletext colors)
        const hasColorMarkup = text.includes('<span class="teletext-');
        
        // Add text to scrolling message log (before the prompt), 40 cells to a row
        const lines = hasColorMarkup ? text.split('\n') : text.split('\n').flatMap((line) => CaveGame.wrap40(line));
        
        for (let i = 0; i < lines.length; i++) {
            const line = lines[i];
            
            // Special handling for quit sequence dots - append to previous line
            if ((line === '..' || line === '.') && this.messageLog.childNodes.length > 3) {
                // Find the last text node before the prompt
                const walker = document.createTreeWalker(
                    this.messageLog,
                    NodeFilter.SHOW_TEXT,
                    null,
                    false
                );
                let lastTextNode = null;
                let node;
                while ((node = walker.nextNode())) {
                    // Stop before the prompt elements
                    if (node.parentNode === this.messageLog && 
                        (node.nextSibling === promptSpan || node.nextSibling === commandDisplay)) {
                        break;
                    }
                    lastTextNode = node;
                }
                if (lastTextNode) {
                    lastTextNode.textContent += line;
                    continue;
                }
            }
            
            // Create span for styled text
            const span = document.createElement('span');
            span.className = `msg-${style}`;
            
            // Use innerHTML if the entire message has color markup, otherwise use textContent
            if (/[\u0080-\u009f]/.test(line)) {
                span.innerHTML = CaveGame.teletextHtml(line);
            } else if (hasColorMarkup) {
                // Use innerHTML for colored text
                span.innerHTML = line;
            } else {
                // Use textContent for plain text (safer)
                span.textContent = line;
            }
            
            // Insert before the prompt
            this.messageLog.insertBefore(span, promptSpan);
            
            // Add newline except after last line
            if (i < lines.length - 1) {
                this.messageLog.insertBefore(document.createTextNode('\n'), promptSpan);
            }
        }
        
        // Add final newline only if not a dot continuation
        if (text !== '..' && text !== '.') {
            this.messageLog.insertBefore(document.createTextNode('\n'), promptSpan);
        }
        
        // Adjust spacer height to keep content at bottom until it fills the screen
        const spacer = this.messageLog.querySelector('.top-spacer');
        if (spacer) {
            const logHeight = this.messageLog.clientHeight;
            const contentHeight = this.messageLog.scrollHeight - spacer.offsetHeight;
            
            if (contentHeight < logHeight) {
                // Content doesn't fill screen yet, adjust spacer
                spacer.style.height = (logHeight - contentHeight) + 'px';
            } else {
                // Content fills screen, remove spacer
                spacer.remove();
            }
        }
        
        // Auto-scroll to bottom
        this.messageLog.scrollTop = this.messageLog.scrollHeight;
    }
    
    addInlinePrompt(promptText) {
        // Add inline prompt on same line (no newline) - for FORCE command
        // Get the prompt elements
        const promptSpan = document.getElementById('prompt');
        const commandDisplay = document.getElementById('command-display');
        
        // Create a span for the inline prompt
        const inlineSpan = document.createElement('span');
        inlineSpan.className = 'inline-prompt';
        inlineSpan.textContent = promptText;
        
        // Insert before the normal prompt
        this.messageLog.insertBefore(inlineSpan, promptSpan);
        
        // Auto-scroll to bottom
        this.messageLog.scrollTop = this.messageLog.scrollHeight;
    }
    
    sendCommand() {
        let command = this.commandInput.value.trim();
        
        // Special case: if holding rope and user presses RETURN (empty command)
        if (this.holdingRope) {
            console.log('🪢 Releasing rope (RETURN pressed)');
            this.holdingRope = false;
            
            // Show the prompt again
            this.promptElement.style.display = 'inline';
            this.commandDisplay.style.display = 'inline';
            const cursor = this.messageLog.querySelector('.cursor');
            if (cursor) cursor.style.display = 'inline';
            
            // Send RELEASE command to server
            if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.ws.send(JSON.stringify({
                    command: 'RELEASE'
                }));
                this.awaitPrompt();
            }
            
            // Clear input
            this.commandInput.value = '';
            this.commandDisplay.textContent = '';
            return;
        }
        
        if (this.inputMode === 'text') {
            // FNK's line: as typed, even when empty ("Not Sent")
            const text = this.commandInput.value;
            this.addMessage(text, 'normal');
            this.inputMode = 'command';
            this.promptElement.textContent = this.normalPrompt || '*';
            if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.ws.send(JSON.stringify({ command: text }));
                this.awaitPrompt();
            }
            this.commandInput.value = '';
            this.commandDisplay.textContent = '';
            return;
        }
        
        if (!command) {
            // 1920 IFA$=CHR$13PRINT:GOTO2050: the line is left, a new prompt comes
            this.addMessage(this.promptElement.textContent, 'normal');
            if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.ws.send(JSON.stringify({ command: '' }));
                this.awaitPrompt();
            }
            return;
        }
        console.log('Sending command:', command); // Debug log
        
        // Add to history
        this.commandHistory.push(command);
        this.historyIndex = this.commandHistory.length;
        
        // Echo command in message log (BBC Micro style - prompt + command scrolls up)
        const promptChar = this.promptElement.textContent;
        this.addMessage(`${promptChar}${command}`, 'normal');
        
        // Send to server; the prompt comes back after the command's output
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify({
                command: command
            }));
            this.awaitPrompt();
        }
        
        // Clear input and display
        this.commandInput.value = '';
        this.commandDisplay.textContent = '';
    }
    
    navigateHistory(direction) {
        if (this.commandHistory.length === 0) {
            return;
        }
        
        this.historyIndex += direction;
        
        if (this.historyIndex < 0) {
            this.historyIndex = 0;
        } else if (this.historyIndex >= this.commandHistory.length) {
            this.historyIndex = this.commandHistory.length;
            this.commandInput.value = '';
            this.commandDisplay.textContent = '';
            return;
        }
        
        this.commandInput.value = this.commandHistory[this.historyIndex];
        this.commandDisplay.textContent = this.commandHistory[this.historyIndex].toUpperCase();
    }
    
    toggleCRTFilter() {
        console.log('Toggling CRT filter from', this.crtFilterEnabled, 'to', !this.crtFilterEnabled);
        this.crtFilterEnabled = !this.crtFilterEnabled;
        localStorage.setItem('crtFilter', this.crtFilterEnabled);
        this.applyCRTFilter();
    }
    
    applyCRTFilter() {
        console.log('Applying CRT filter:', this.crtFilterEnabled);
        const introScreen = document.getElementById('intro-screen');
        if (introScreen) introScreen.classList.toggle('crt-filter', this.crtFilterEnabled);
        if (this.crtFilterEnabled) {
            this.loginScreen.classList.add('crt-filter');
            this.gameScreen.classList.add('crt-filter');
            this.crtToggle.classList.add('active');
        } else {
            this.loginScreen.classList.remove('crt-filter');
            this.gameScreen.classList.remove('crt-filter');
            this.crtToggle.classList.remove('active');
        }
    }
    
    playBeep(count = 1) {
        // Check if sound is enabled
        if (!this.soundEnabled) {
            return;
        }
        
        // Simulate BBC Micro VDU7 beep
        // Characteristics: ~1000Hz square wave, ~100ms duration
        
        // Lazy initialize audio context (requires user interaction)
        if (!this.audioContext) {
            try {
                this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            } catch (e) {
                console.warn('Web Audio API not supported:', e);
                return;
            }
        }
        
        // Play multiple beeps with slight gaps
        for (let i = 0; i < count; i++) {
            const oscillator = this.audioContext.createOscillator();
            const gainNode = this.audioContext.createGain();
            
            oscillator.connect(gainNode);
            gainNode.connect(this.audioContext.destination);
            
            // BBC Micro beep characteristics
            oscillator.frequency.value = 1000; // Hz - classic BBC Micro frequency
            oscillator.type = 'square'; // Square wave for authentic 8-bit sound
            
            // Volume envelope (quick attack/decay for crisp beep)
            const startTime = this.audioContext.currentTime + (i * 0.15); // 150ms between beeps
            gainNode.gain.setValueAtTime(0.3, startTime); // Moderate volume
            gainNode.gain.exponentialRampToValueAtTime(0.01, startTime + 0.1); // Quick decay
            
            oscillator.start(startTime);
            oscillator.stop(startTime + 0.1); // 100ms duration
        }
    }
    
    // SOUND chan,amp,pitch,dur: a square wave at the 76489's nearest period
    // (pitch 0 is 123.5 Hz), amplitude -15 loudest, duration in twentieths
    playSound({ amplitude = -15, pitch = 53, duration = 1 }) {
        if (!this.soundEnabled) return;
        if (!this.audioContext) {
            try { this.audioContext = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { return; }
        }
        const period = Math.round(4000000 / (32 * 123.47 * Math.pow(2, pitch / 48)));
        const osc = this.audioContext.createOscillator();
        const gain = this.audioContext.createGain();
        osc.type = 'square';
        osc.frequency.value = 4000000 / (32 * period);
        gain.gain.value = 0.3 * Math.min(15, -amplitude) / 15;
        osc.connect(gain);
        gain.connect(this.audioContext.destination);
        const t = this.audioContext.currentTime;
        osc.start(t);
        osc.stop(t + duration / 20);
    }

    // RETURN pressed: the prompt goes until the server has answered, so the
    // room (after PROCK's delay) comes first, then "*". What's typed
    // meanwhile is kept, as the BBC's keyboard buffer kept it
    awaitPrompt() {
        this.messageLog.classList.add('busy');
        clearTimeout(this.promptTimer);
        this.promptTimer = setTimeout(() => this.promptReady(), 10000);   // never left without one
    }

    promptReady() {
        clearTimeout(this.promptTimer);
        this.messageLog.classList.remove('busy');
        this.messageLog.scrollTop = this.messageLog.scrollHeight;
    }

    // V, sobering as the server's FNG does (1460: 0.001 a pass, 11.2 passes a second)
    vodkaLevel() {
        const p = this.playerData;
        if (!p || !(p.vodka_level > 1)) return 1;
        const passes = (performance.now() - (p.vodkaAt || performance.now())) / (1000 / 11.2);
        return Math.max(1, p.vodka_level - passes * 0.001);
    }

    // 1440-1450: RND(25)-1<V turns the key to CHR$(64+RND(26)), then again swallows it
    drunkKey(key) {
        const v = this.vodkaLevel();
        if (v <= 1) return key;
        const chance = Math.min(25, Math.ceil(v + 1) - 1) / 25;
        if (Math.random() < chance) key = String.fromCharCode(65 + Math.floor(Math.random() * 26));
        if (Math.random() < chance) key = null;
        return key;
    }

    // A key as if typed: a letter into the line (with its rules), or RETURN
    typeKey(key) {
        if (!this.gameScreen.classList.contains('active') || this.commandInput.disabled) return;
        if (this.holdingRope) return;
        if (this.singleKeyMode) {
            this.commandInput.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));
            return;
        }
        if (key === 'Enter') { this.sendCommand(); return; }
        if (key.length !== 1) return;
        this.commandInput.value += key;
        this.commandInput.dispatchEvent(new Event('input', { bubbles: true }));
    }

    // FNG's passes: drunk, a letter can come with no key pressed at all
    startDrunkPasses() {
        if (this.drunkTimer) return;
        this.drunkTimer = setInterval(() => {
            if (this.vodkaLevel() <= 1) return;
            const key = this.drunkKey(null);
            if (key) this.typeKey(key);
        }, 1000 / 11.2);
    }

    async playDiskOperation(type = 'read') {
        // Play complete disk operation using real BBC Micro disk sounds
        // Returns a promise that resolves when sound completes
        if (!this.soundEnabled) {
            // Still add delay even if sound is off (authentic disk timing)
            return new Promise(resolve => {
                setTimeout(resolve, type === 'read' ? 400 : 600);
            });
        }
        
        console.log('🖴 Playing disk operation:', type);
        
        return new Promise(async (resolve) => {
            // Play seek.wav first
            await this.playWavFile('/static/sounds/seek.wav');
            
            // Small delay between seek and steps
            await new Promise(r => setTimeout(r, 100));
            
            // Play step.wav 2-3 times
            const steps = 2 + Math.floor(Math.random() * 2); // 2-3 steps
            console.log('   Playing', steps, 'steps');
            for (let i = 0; i < steps; i++) {
                await this.playWavFile('/static/sounds/step.wav');
                if (i < steps - 1) {
                    await new Promise(r => setTimeout(r, 50)); // 50ms between steps
                }
            }
            
            // Resolve after operation completes
            setTimeout(resolve, type === 'read' ? 200 : 400);
        });
    }
    
    async playWavFile(url) {
        // Play a WAV file using Web Audio API
        if (!this.soundEnabled) {
            return;
        }
        
        // Lazy initialize audio context
        if (!this.audioContext) {
            try {
                this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
                console.log('   Audio context created:', this.audioContext.state);
            } catch (e) {
                console.error('   Failed to create audio context:', e);
                return;
            }
        }
        
        // Resume audio context if suspended (browser autoplay policy)
        if (this.audioContext.state === 'suspended') {
            await this.audioContext.resume();
        }
        
        try {
            let audioBuffer;
            
            // Check if we have a preloaded buffer for this sound
            if (url === '/static/sounds/seek.wav' && this.audioBuffers.seek) {
                audioBuffer = this.audioBuffers.seek;
                console.log('   Using cached seek.wav');
            } else if (url === '/static/sounds/step.wav' && this.audioBuffers.step) {
                audioBuffer = this.audioBuffers.step;
                console.log('   Using cached step.wav');
            } else {
                // Fetch and decode the audio file
                console.log('   Fetching audio file:', url);
                const response = await fetch(url);
                const arrayBuffer = await response.arrayBuffer();
                audioBuffer = await this.audioContext.decodeAudioData(arrayBuffer);
            }
            
            // Create and play the sound
            const source = this.audioContext.createBufferSource();
            source.buffer = audioBuffer;
            source.connect(this.audioContext.destination);
            
            // Return a promise that resolves when the sound finishes
            return new Promise((resolve) => {
                source.onended = resolve;
                source.start(0);
            });
        } catch (e) {
            console.error('   Error playing WAV file:', url, e);
        }
    }
    
    async preloadSounds() {
        // Preload disk sound effects for instant playback
        console.log('🔊 Preloading disk sound effects...');
        
        try {
            // Initialize audio context
            if (!this.audioContext) {
                this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            }
            
            // Preload seek.wav
            const seekResponse = await fetch('/static/sounds/seek.wav');
            const seekBuffer = await seekResponse.arrayBuffer();
            this.audioBuffers.seek = await this.audioContext.decodeAudioData(seekBuffer);
            console.log('   ✅ Preloaded seek.wav');
            
            // Preload step.wav
            const stepResponse = await fetch('/static/sounds/step.wav');
            const stepBuffer = await stepResponse.arrayBuffer();
            this.audioBuffers.step = await this.audioContext.decodeAudioData(stepBuffer);
            console.log('   ✅ Preloaded step.wav');
            
            console.log('🔊 All disk sounds preloaded successfully!');
        } catch (e) {
            console.error('⚠️  Failed to preload sounds:', e);
            // Non-fatal - sounds will be loaded on-demand if preload fails
        }
    }
    
    toggleSound() {
        console.log('Toggling sound from', this.soundEnabled, 'to', !this.soundEnabled);
        this.soundEnabled = !this.soundEnabled;
        localStorage.setItem('soundEnabled', this.soundEnabled);
        this.applySoundState();
    }
    
    applySoundState() {
        console.log('Applying sound state:', this.soundEnabled);
        if (this.soundEnabled) {
            this.soundToggle.classList.add('active');
            this.soundToggle.querySelector('.button-label').textContent = '🔊';
        } else {
            this.soundToggle.classList.remove('active');
            this.soundToggle.querySelector('.button-label').textContent = '🔇';
        }
    }
    
    // *GOING (static/js/intro.js), then logging on again starts the sequence again
    async showGoing() {
        const introScreen = document.getElementById('intro-screen');
        const canvas = document.getElementById('intro-canvas');
        if (window.CaveIntro && introScreen && canvas) {
            this.loginInputEnabled = false;
            this.loginScreen.classList.remove('active');
            this.gameScreen.classList.remove('active');
            introScreen.classList.add('active');
            try {
                await window.CaveIntro.goodbye(canvas, { soundEnabled: () => this.soundEnabled,
                                                          restartHint: document.getElementById('restart-hint') });
            } catch (e) {
                console.error('GOING screen failed:', e);
            }
            introScreen.classList.remove('active');
            return this.runIntro();
        }
        this.showPlainGoing();
    }

    // Without static/js/intro.js: GOING's screen in HTML
    showPlainGoing() {
        // Display the GOING farewell screen (matching BBC Micro assembly code)
        // CHR$134 = Yellow, CHR$141 = Double height, CHR$129 = Cyan
        this.loginDisplay.innerHTML = `


<span style="color: #00ffff;">You have just left..</span>

<span class="double-height" style="color: #ff0000;">  CAVE</span>

<span style="color: #00ffff;">(C) 1985 XOB Partners.</span>


<span style="color: #ffffff;">Press any key to start again...</span>`;
        
        this.loginScreen.classList.add('active');
        this.gameScreen.classList.remove('active');
        
        // Disable login input handler while on GOING screen
        this.loginInputEnabled = false;
        
        // Wait for any keypress to return to login
        const returnToLogin = (e) => {
            // Prevent this key from being processed by login handler
            e.preventDefault();
            e.stopPropagation();
            document.removeEventListener('keydown', returnToLogin);
            
            // Logging on again starts the loading sequence again
            this.startIntro();
        };
        document.addEventListener('keydown', returnToLogin);
    }
    
    showLogin() {
        this.loginScreen.classList.add('active');
        this.gameScreen.classList.remove('active');
    }
    
    showGame() {
        this.inGame = true;
        // Clear all previous messages but keep the prompt
        // Remove all child nodes except the last 3 (prompt, command-display, cursor)
        while (this.messageLog.childNodes.length > 3) {
            this.messageLog.removeChild(this.messageLog.firstChild);
        }
        
        this.statusMessagesElement.textContent = '';
        this.statusMessages = [];
        
        // Clear command input and re-enable it
        this.commandInput.value = '';
        this.commandInput.disabled = false;
        this.commandInput.style.opacity = '1';
        this.commandDisplay.textContent = '';
        
        // Reset rope holding state
        this.holdingRope = false;
        
        // Show the prompt elements (in case they were hidden)
        this.promptElement.style.display = 'inline';
        this.commandDisplay.style.display = 'inline';
        const cursor = this.messageLog.querySelector('.cursor');
        if (cursor) cursor.style.display = 'inline';
        
        // Switch screens
        this.loginScreen.classList.remove('active');
        this.gameScreen.classList.add('active');
        
        // Check if map is available from server config
        this.checkMapAvailability();
        
        this.commandInput.focus();
    }
    
    async checkMapAvailability() {
        // Fetch config from server to check if map is available
        try {
            const response = await fetch('/api/config');
            const config = await response.json();
            
            // Show/hide map button based on config
            if (this.mapButton) {
                if (config.map_available) {
                    this.mapButton.style.display = 'block';
                } else {
                    this.mapButton.style.display = 'none';
                }
            }
        } catch (e) {
            console.error('Failed to fetch config:', e);
            // Default to showing map button if fetch fails
            if (this.mapButton) {
                this.mapButton.style.display = 'block';
            }
        }
    }
    
    openMap() {
        // Open map in new tab (not popup window)
        if (this.mapWindow && !this.mapWindow.closed) {
            this.mapWindow.focus();
        } else {
            this.mapWindow = window.open('/map', '_blank');
            
            // Send initial position when map loads
            if (this.mapWindow) {
                // Wait a bit for the map to load before sending position
                setTimeout(() => {
                    this.updateMapPosition();
                }, 1000);
            }
        }
    }
    
    updateMapPosition() {
        // Send current room to map window if open
        if (this.mapWindow && !this.mapWindow.closed && this.playerData.room_id) {
            try {
                this.mapWindow.postMessage({
                    type: 'player_position',
                    room_id: this.playerData.room_id
                }, '*');
            } catch (e) {
                console.log('Could not update map position:', e);
            }
        }
    }
}

// CAVE's line editor (PROCS, lines 1880-2020): letters and one space, the
// first word in capitals, then a capital and small letters, 30 at most
CaveGame.caveCase = function (typed) {
    let out = '';
    for (const ch of typed) {
        if (ch === ' ') {
            if (out && !out.includes(' ')) out += ' ';
            continue;
        }
        if (!/^[A-Za-z]$/.test(ch) || out.length >= 30) continue;
        if (!out.includes(' ')) out += ch.toUpperCase();
        else if (out.indexOf(' ') < out.length - 1) out += ch.toLowerCase();
        else out += ch.toUpperCase();
    }
    return out;
};

// MODE 7's 40 columns: a line is cut into rows of 40 cells (a control code
// takes one), and one that fills its last row exactly leaves a blank row,
// as the cursor has already moved down when the newline comes
CaveGame.wrap40 = function (line) {
    const cells = Array.from(line);
    if (cells.length <= 40) return cells.length === 40 ? [line, ''] : [line];
    const rows = [];
    for (let i = 0; i < cells.length; i += 40) rows.push(cells.slice(i, i + 40).join(''));
    if (cells.length % 40 === 0) rows.push('');
    return rows;
};

// FNK (line 4280): any printable character, up to the limit
CaveGame.fnkCase = function (typed, max) {
    return Array.from(typed).filter((ch) => ch >= ' ' && ch <= '~').join('').slice(0, max);
};

// One MODE 7 line with its control codes (CHR$128-159): each takes a cell,
// shown as a space; colours, flashing and double height run to the line's end
CaveGame.teletextHtml = function (line) {
    const colours = { 1: 'red', 2: 'green', 3: 'yellow', 4: 'blue', 5: 'magenta', 6: 'cyan', 7: 'white' };
    const escape = (t) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    let colour = null, flash = false, double = false, out = '', run = '';
    const flush = () => {
        if (!run) return;
        const classes = [colour && `teletext-${colour}`, flash && 'teletext-flash'].filter(Boolean).join(' ');
        out += classes ? `<span class="${classes}">${escape(run)}</span>` : escape(run);
        run = '';
    };
    for (const ch of line) {
        const c = ch.charCodeAt(0);
        if (c >= 0x80 && c <= 0x9f) {
            const code = c & 0x1f;
            run += ' ';
            flush();
            if (code >= 1 && code <= 7) colour = colours[code];
            else if (code === 8) flash = true;
            else if (code === 9) flash = false;
            else if (code === 13) double = true;
        } else {
            run += ch;
        }
    }
    flush();
    return double ? `<span class="double-height">${out}</span>` : out;
};

// Initialize game when page loads
document.addEventListener('DOMContentLoaded', () => {
    window.game = new CaveGame();
});
