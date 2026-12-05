const official = 'https://api.telegram.org';
const local = 'http://127.0.0.1:18080';
const bundle = 'https://ichinya.github.io/tg-selfhost-botapi/assets/downloads/botapi-migrator.pyz';
const directions = ['cloud_to_local', 'local_to_local', 'local_to_cloud', 'webhook_only'];

function endpoint(value) {
  if (!/^https?:\/\//i.test(value) || /[\s\\%?#\x00-\x1f\x7f]/.test(value) ||
      /\/(?:\.{1,2})(?:\/|$)|\/bot\d+:/i.test(value)) throw Error('Укажите базовый HTTP(S)-адрес Bot API.');
  const url = new URL(value);
  if (url.username || url.password) throw Error('Уберите учётные данные из адреса.');
  return url.href.replace(/\/+$/, '');
}

export function configuration(direction, action, source, target) {
  if (!directions.includes(direction) || !['preserve','set','polling'].includes(action)) throw Error('Проверьте режим.');
  source = endpoint(source);
  target = endpoint(target);
  if ((source === target) !== (direction === 'webhook_only')) throw Error('Для переноса нужны два разных сервера.');
  if ((direction === 'cloud_to_local' && source !== official) || (direction === 'local_to_cloud' && target !== official) ||
      (direction === 'local_to_local' && [source, target].includes(official))) throw Error('Адреса не соответствуют направлению.');
  return {state_dir: 'state', allowed_endpoints: [...new Set([source, target])], evidence_file: 'deployment.json',
    trust_file: null, fixture: false, form_defaults: {direction, action, source, target}};
}

export function launchCommands(config) {
  return [
    '(', 'set -eu', 'umask 077', 'mkdir -p "$HOME/botapi-migration"', 'cd "$HOME/botapi-migration"',
    'pkg=$(mktemp ./.migrator.XXXXXXXX)', 'curl -fsSL ' + bundle + ' -o "$pkg"',
    'mv -- "$pkg" botapi-migrator.pyz', 'cfg=helper.json', 'if [ -e "$cfg" ]; then cfg=$(mktemp ./helper.XXXXXXXX.json); fi',
    'cat > "$cfg" <<\'BOTAPI_CONFIG\'', JSON.stringify(config, null, 2), 'BOTAPI_CONFIG',
    'python3 botapi-migrator.pyz --config "$cfg"', ')'
  ].join('\n');
}

// These are commands for the canonical CLI. Planning does not perform the transfer.
export function planCommands(config, queueAck) {
  const {source, target, action, direction} = config.form_defaults;
  const quote = value => "'" + value.replaceAll("'", "'\\''") + "'";
  const options = ['--source ' + quote(source), '--target ' + quote(target), '--direction ' + direction, '--action ' + action];
  if (direction === 'local_to_cloud') {
    if (!queueAck) return '';
    options.push('--target-local-mode false', '--queue-limitation-ack');
  } else if (target === official) {
    options.push('--target-local-mode false');
  } else {
    options.push('--evidence-file "$PWD/deployment.json"');
  }
  if (action !== 'polling') options.push('--profile-file "$PWD/profile.json"');
  const cli = 'python3 botapi-migrator.pyz cli ';
  const operation = ' --operation bot-move --state-dir "$MIGRATION_STATE_DIR"';
  return ['cd "$HOME/botapi-migration" || exit 1', 'export MIGRATION_STATE_DIR="$PWD/state"',
    cli + 'plan' + operation + ' ' + options.join(' ') + ' &&',
    '  ' + cli + 'export' + operation].join('\n');
}

function setup() {
  const byId = id => document.getElementById(id);
  const direction = byId('direction'), source = byId('source'), target = byId('target');
  const output = byId('config'), commands = byId('commands'), notice = byId('notice');
  const copy = byId('copy'), download = byId('download');
  const plan = byId('plan'), copyPlan = byId('copy-plan'), queueAck = byId('queue-ack');
  function render() {
    byId('queue-label').hidden = direction.value !== 'local_to_cloud';
    if (direction.value === 'webhook_only') target.value = source.value;
    try {
      const config = configuration(direction.value, byId('action').value, source.value, target.value);
      output.textContent = JSON.stringify(config, null, 2);
      commands.textContent = launchCommands(config);
      plan.textContent = planCommands(config, queueAck.checked);
      copyPlan.disabled = !plan.textContent;
      notice.textContent = '';
      copy.disabled = download.disabled = false;
    } catch (error) {
      output.textContent = commands.textContent = plan.textContent = '';
      copyPlan.disabled = true;
      notice.textContent = error instanceof TypeError ? 'Проверьте адрес Bot API.' : error.message;
      copy.disabled = download.disabled = true;
    }
  }
  function changeDirection() {
    queueAck.checked = false;
    source.readOnly = direction.value === 'cloud_to_local';
    target.readOnly = ['local_to_cloud', 'webhook_only'].includes(direction.value);
    if (source.readOnly) source.value = official;
    else if (source.value === official) source.value = local;
    if (direction.value === 'local_to_cloud') target.value = official;
    else if (direction.value === 'local_to_local' && [source.value, official].includes(target.value)) target.value = '';
    else if (direction.value === 'cloud_to_local' && (!target.value || target.value === official)) target.value = local;
    render();
  }
  byId('setup').addEventListener('submit', event => event.preventDefault());
  byId('setup').addEventListener('input', render);
  direction.addEventListener('change', changeDirection);
  queueAck.addEventListener('change', render);
  async function copyOutput(element) {
    try { await navigator.clipboard.writeText(element.textContent); notice.textContent = 'Команды скопированы.'; }
    catch { const range = document.createRange(); range.selectNodeContents(element);
      const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
      notice.textContent = 'Команды выделены. Скопируйте их вручную.'; }
  }
  copy.addEventListener('click', () => copyOutput(commands));
  copyPlan.addEventListener('click', () => copyOutput(plan));
  download.addEventListener('click', () => {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([output.textContent + '\n'], {type: 'application/json'}));
    link.download = 'helper.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });
  changeDirection();
}

if (typeof document !== 'undefined') setup();
