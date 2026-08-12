const state = {
  expression: '',
  result: 0,
  ans: 0,
  memory: 0,
  angleMode: 'DEG',
  justEvaluated: false,
  history: JSON.parse(localStorage.getItem('nexus-history') || '[]'),
};

const expressionDisplay = document.querySelector('#expression-display');
const resultDisplay = document.querySelector('#result-display');
const displayLabel = document.querySelector('#display-label');
const displayMeta = document.querySelector('#display-meta');
const angleReadout = document.querySelector('#angle-readout');
const historyList = document.querySelector('#history-list');
const historyCount = document.querySelector('#history-count');
const toast = document.querySelector('#toast');

function formatNumber(value) {
  if (!Number.isFinite(value)) return 'Error';
  if (value === 0) return '0';
  if (Math.abs(value) >= 1e10 || Math.abs(value) < 1e-8) return value.toExponential(8);
  return Number(value.toPrecision(12)).toLocaleString('en-US', { maximumFractionDigits: 12 });
}

function isOperator(value) {
  return ['+', '-', '*', '/', '%', '^'].includes(value);
}

function render() {
  expressionDisplay.textContent = state.expression || '0';
  resultDisplay.textContent = formatNumber(state.result);
  angleReadout.textContent = state.angleMode;
  document.querySelectorAll('.angle-button').forEach((button) => {
    button.classList.toggle('active', button.dataset.angle === state.angleMode);
  });
  renderHistory();
}

function appendValue(value) {
  if (state.justEvaluated && !isOperator(value)) state.expression = '';
  if (state.justEvaluated && isOperator(value)) state.expression = String(state.result);
  state.justEvaluated = false;
  state.expression += value;
  displayLabel.textContent = 'INPUT BUFFER';
  displayMeta.textContent = 'Ready to calculate';
  render();
}

function deleteLast() {
  state.justEvaluated = false;
  state.expression = state.expression.slice(0, -1);
  displayLabel.textContent = state.expression ? 'INPUT BUFFER' : 'READY FOR INPUT';
  render();
}

function clearCalculator() {
  state.expression = '';
  state.result = 0;
  state.justEvaluated = false;
  displayLabel.textContent = 'READY FOR INPUT';
  displayMeta.textContent = 'Enter an expression to begin';
  render();
}

async function calculate() {
  if (!state.expression.trim()) return;
  displayLabel.textContent = 'CALCULATING…';
  displayMeta.textContent = 'Using ' + state.angleMode.toLowerCase() + ' mode';
  try {
    const response = await fetch('/api/calc', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ expression: state.expression, angle_mode: state.angleMode, ans: state.ans }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'Unable to calculate');
    state.result = data.result;
    state.ans = data.result;
    state.justEvaluated = true;
    state.history.unshift({ expression: data.expression, result: data.result, mode: data.angle_mode });
    state.history = state.history.slice(0, 12);
    localStorage.setItem('nexus-history', JSON.stringify(state.history));
    displayLabel.textContent = 'CALCULATION COMPLETE';
    displayMeta.textContent = 'Result stored in ANS';
    render();
  } catch (error) {
    displayLabel.textContent = 'CALCULATION ERROR';
    displayMeta.textContent = error.message;
    showToast(error.message);
    render();
  }
}

function renderHistory() {
  historyCount.textContent = state.history.length;
  if (!state.history.length) {
    historyList.innerHTML = '<div class="empty-state"><span class="empty-glyph">⌁</span><strong>No calculations yet</strong><span>Your recent results will appear here.</span></div>';
    return;
  }
  historyList.innerHTML = state.history.map((item, index) => (
    '<button class="history-item" data-history-index="' + index + '">' +
      '<span class="history-expression">' + escapeHtml(item.expression) + '<span class="history-mode">' + item.mode + '</span></span>' +
      '<span class="history-result">= ' + formatNumber(item.result) + '</span>' +
    '</button>'
  )).join('');
}

function escapeHtml(value) {
  return value.replace(/[&<>'"]/g, (character) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[character]);
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add('show');
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.remove('show'), 2200);
}

document.querySelectorAll('[data-value]').forEach((button) => {
  button.addEventListener('click', () => appendValue(button.dataset.value));
});

document.querySelectorAll('[data-angle]').forEach((button) => {
  button.addEventListener('click', () => {
    state.angleMode = button.dataset.angle;
    displayMeta.textContent = state.angleMode.toLowerCase() + ' mode selected';
    render();
  });
});

document.querySelector('[data-action="equals"]').addEventListener('click', calculate);
document.querySelector('[data-action="delete"]').addEventListener('click', deleteLast);
document.querySelector('[data-action="clear"]').addEventListener('click', clearCalculator);

document.querySelector('[data-action="memory-clear"]').addEventListener('click', () => { state.memory = 0; showToast('Memory cleared'); });
document.querySelector('[data-action="memory-recall"]').addEventListener('click', () => appendValue(String(state.memory)));
document.querySelector('[data-action="memory-add"]').addEventListener('click', () => { state.memory += state.result; showToast('Memory: ' + formatNumber(state.memory)); });
document.querySelector('[data-action="memory-subtract"]').addEventListener('click', () => { state.memory -= state.result; showToast('Memory: ' + formatNumber(state.memory)); });

document.querySelector('#clear-history').addEventListener('click', () => {
  state.history = [];
  localStorage.removeItem('nexus-history');
  render();
  showToast('History cleared');
});

document.querySelector('#copy-result').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(String(state.result));
    showToast('Result copied');
  } catch {
    showToast('Copy is unavailable in this browser');
  }
});

historyList.addEventListener('click', (event) => {
  const item = event.target.closest('[data-history-index]');
  if (!item) return;
  const record = state.history[Number(item.dataset.historyIndex)];
  state.expression = record.expression;
  state.result = record.result;
  state.ans = record.result;
  state.angleMode = record.mode;
  state.justEvaluated = false;
  displayLabel.textContent = 'HISTORY RESTORED';
  displayMeta.textContent = 'Edit or calculate again';
  render();
});

document.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === '=') { event.preventDefault(); calculate(); return; }
  if (event.key === 'Escape') { clearCalculator(); return; }
  if (event.key === 'Backspace') { deleteLast(); return; }
  if (/^[0-9.+\-*/%^()]$/.test(event.key)) appendValue(event.key);
});

render();
