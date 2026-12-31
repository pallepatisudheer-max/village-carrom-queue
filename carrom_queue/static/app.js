(function () {
  const currentTeam = document.getElementById('current-team');
  if (!currentTeam) return;
  const currentSub = document.getElementById('current-sub');
  const matchClock = document.getElementById('match-clock');
  const waitingList = document.getElementById('waiting-list');
  const waitingCount = document.getElementById('waiting-count');
  const qrModal = document.getElementById('qr-modal');
  const showQr = document.getElementById('show-qr');
  const closeQr = document.getElementById('close-qr');
  let lastQueueSignature = null;
  let lastPlayingId = null;
  let timerInterval = null;
  let remainingSeconds = null;\n  let serverClockOffsetMs = 0;

  if (showQr && qrModal) {
    showQr.addEventListener('click', () => { qrModal.hidden = false; });
    closeQr.addEventListener('click', () => { qrModal.hidden = true; });
    qrModal.addEventListener('click', (event) => { if (event.target === qrModal) qrModal.hidden = true; });
    document.addEventListener('keydown', (event) => { if (event.key === 'Escape') qrModal.hidden = true; });
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]);
  }
  function formatRegistrationTime(isoString) {
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return 'Time unavailable';
    return `${new Intl.DateTimeFormat('en-IN', { day:'2-digit', month:'short', year:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit', hour12:true, timeZone:'Asia/Kolkata' }).format(date)} IST`;
  }
  function clockText(seconds) {
    const safe = Math.max(0, seconds || 0);
    return `${String(Math.floor(safe / 60)).padStart(2,'0')}:${String(safe % 60).padStart(2,'0')}`;
  }
  function elapsedText(seconds) {
    const safe = Math.max(0, Math.floor(seconds || 0));
    const hours = Math.floor(safe / 3600);
    const minutes = Math.floor((safe % 3600) / 60);
    const secs = safe % 60;
    return `${String(hours).padStart(2,'0')}:${String(minutes).padStart(2,'0')}:${String(secs).padStart(2,'0')}`;
  }
  function updateWaitingAges() {
    const now = Date.now() + serverClockOffsetMs;
    document.querySelectorAll('[data-registered-at]').forEach((node) => {
      const registeredAt = Date.parse(node.dataset.registeredAt);
      if (!Number.isNaN(registeredAt)) {
        node.textContent = elapsedText((now - registeredAt) / 1000);
      }
    });
  }
  function startCountdown(seconds) {
    remainingSeconds = seconds;
    if (timerInterval) window.clearInterval(timerInterval);
    const paint = () => {
      if (remainingSeconds === null) { matchClock.textContent = 'Match timer: --:--'; return; }
      matchClock.textContent = `Time remaining: ${clockText(remainingSeconds)}`;
      matchClock.classList.toggle('timer-low', remainingSeconds <= 120);
      if (remainingSeconds > 0) remainingSeconds -= 1;
    };
    paint();
    timerInterval = window.setInterval(paint, 1000);
  }
  function showRegistrationPopup() {
    const success = document.querySelector('.flash.success');
    if (!success || !success.textContent.includes('Registered at')) return;
    const overlay = document.createElement('div');
    overlay.className = 'notice-modal';
    overlay.innerHTML = `<div class="notice-dialog" role="dialog" aria-modal="true"><div class="notice-icon">✓</div><h3>Team registered!</h3><p>${escapeHtml(success.textContent.trim())}</p><button type="button" class="button button-primary full-button">Got it</button></div>`;
    document.body.appendChild(overlay);
    overlay.querySelector('button').addEventListener('click', () => overlay.remove());
    overlay.addEventListener('click', (event) => { if (event.target === overlay) overlay.remove(); });
  }
  showRegistrationPopup();

  async function refreshQueue() {
    try {
      const response = await fetch('/api/queue', { cache:'no-store' });
      if (!response.ok) throw new Error('Could not load queue');
      const data = await response.json();
      const playingId = data.playing ? data.playing.id : null;
      if (playingId !== lastPlayingId) {
        currentTeam.innerHTML = data.playing
          ? `<span class="player-highlight">${escapeHtml(data.playing.player_one)}</span><span class="team-amp">&</span><span class="player-highlight">${escapeHtml(data.playing.player_two)}</span>`
          : 'Carrom board is free';
        currentSub.textContent = data.playing
          ? `Registered: ${formatRegistrationTime(data.playing.created_at)} · ${data.playing.duration_minutes}-minute match`
          : 'Waiting for the manager to start the first team.';
        currentTeam.classList.remove('team-arrived'); void currentTeam.offsetWidth;
        if (data.playing) currentTeam.classList.add('team-arrived');
        lastPlayingId = playingId;
      }
      startCountdown(data.playing ? data.playing.remaining_seconds : null);
      waitingCount.textContent = `${data.queue.length} ${data.queue.length === 1 ? 'team' : 'teams'}`;
      const signature = JSON.stringify(data.queue.map((team) => [team.id, team.position]));
      if (signature !== lastQueueSignature) {
        waitingList.innerHTML = data.queue.length ? data.queue.map((team, index) => `
          <div class="waiting-row" style="--row-index:${index}"><span class="position">${team.position}</span>
            <div class="waiting-details"><div class="waiting-names"><strong class="player-highlight">${escapeHtml(team.player_one)}</strong><span>&</span><strong class="player-highlight">${escapeHtml(team.player_two)}</strong></div>
            <div class="registered-time">Registered: ${formatRegistrationTime(team.created_at)}</div>
            <div class="waiting-age-line">Waiting for <strong data-registered-at="${escapeHtml(team.created_at)}">00:00:00</strong></div></div></div>`).join('')
          : '<div class="empty-state">No teams waiting. Be the first to register!</div>';
        waitingList.classList.remove('queue-updated'); void waitingList.offsetWidth; waitingList.classList.add('queue-updated');
        lastQueueSignature = signature;
      }
    } catch (error) {
      currentTeam.textContent = 'Unable to load the board';
      currentSub.textContent = 'Check your internet connection and refresh the page.';
    }
  }
  refreshQueue();
  window.setInterval(refreshQueue, 5000);\n  window.setInterval(updateWaitingAges, 1000);
})();
