const state = { video: null };
const form = document.querySelector('#video-form');
const chatForm = document.querySelector('#chat-form');
const status = document.querySelector('#status');
const workspace = document.querySelector('#workspace');
const messages = document.querySelector('#messages');

function setStatus(text, kind = '') {
  status.textContent = text;
  status.className = `status ${kind}`;
}

function errorMessage(error) {
  return error?.detail || error?.message || 'Something went wrong. Please try again.';
}

async function request(path, options) {
  const response = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...options });
  const data = await response.json();
  if (!response.ok) throw new Error(errorMessage(data));
  return data;
}

function addMessage(role, text, sources = []) {
  const empty = document.querySelector('.empty-message');
  if (empty) empty.remove();
  const item = document.createElement('div');
  item.className = `message ${role}`;
  item.textContent = text;
  messages.appendChild(item);
  if (sources.length) {
    const sourceBlock = document.createElement('div');
    sourceBlock.className = 'sources';
    sourceBlock.textContent = `${sources.length} transcript excerpts retrieved for this answer.`;
    messages.appendChild(sourceBlock);
  }
  messages.scrollTop = messages.scrollHeight;
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const url = document.querySelector('#youtube-url').value.trim();
  if (!url) return;
  setStatus('Fetching transcript · building semantic index · please hold', 'loading');
  const button = form.querySelector('button');
  button.disabled = true;
  try {
    const video = await request('/api/index', { method: 'POST', body: JSON.stringify({ url }) });
    state.video = video;
    document.querySelector('#video-title').textContent = video.title;
    document.querySelector('#video-meta').textContent = `${video.url} · ${video.chunks} indexed transcript chunks`;
    document.querySelector('#chunk-badge').textContent = `${video.chunks} CHUNKS`;
    document.querySelector('#video-id-label').textContent = video.video_id;
    document.querySelector('#youtube-player').src = `https://www.youtube.com/embed/${video.video_id}?rel=0`;
    document.querySelector('#summary-copy').textContent = 'A concise reading of the film will appear here.';
    document.querySelector('#summary-copy').classList.add('placeholder');
    messages.innerHTML = '<div class="empty-message">Ask about an idea, a quote, a person, or the film\'s central argument.</div>';
    workspace.classList.remove('is-hidden');
    workspace.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setStatus('Film indexed and ready for questions');
  } catch (error) {
    setStatus(errorMessage(error), 'error');
  } finally {
    button.disabled = false;
  }
});

document.querySelector('#summary-button').addEventListener('click', async (event) => {
  if (!state.video) return;
  const button = event.currentTarget;
  button.disabled = true;
  button.innerHTML = 'Reading the film <span>…</span>';
  try {
    const data = await request('/api/summary', { method: 'POST', body: JSON.stringify({ video_id: state.video.video_id }) });
    const summary = document.querySelector('#summary-copy');
    summary.textContent = data.summary;
    summary.classList.remove('placeholder');
    button.innerHTML = 'Refresh summary <span>✦</span>';
  } catch (error) {
    setStatus(errorMessage(error), 'error');
    button.innerHTML = 'Make a summary <span>✦</span>';
  } finally {
    button.disabled = false;
  }
});

chatForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!state.video) return;
  const input = document.querySelector('#question');
  const question = input.value.trim();
  if (!question) return;
  addMessage('user', question);
  input.value = '';
  const submit = chatForm.querySelector('button');
  submit.disabled = true;
  submit.textContent = '…';
  try {
    const data = await request('/api/chat', { method: 'POST', body: JSON.stringify({ video_id: state.video.video_id, question }) });
    addMessage('assistant', data.answer, data.sources);
  } catch (error) {
    addMessage('assistant', errorMessage(error));
  } finally {
    submit.disabled = false;
    submit.textContent = '↗';
  }
});
