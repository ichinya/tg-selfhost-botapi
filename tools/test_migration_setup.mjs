import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {configuration, launchCommands, planCommands} from '../assets/js/migration-setup.mjs';

const cloud = 'https://api.telegram.org', self = 'http://127.0.0.1:18080';
const example = JSON.parse(readFileSync(new URL('../assets/downloads/helper.example.json', import.meta.url)));
assert.deepEqual(configuration('cloud_to_local', 'preserve', cloud, self), example);
for (const [direction, source, target] of [
  ['cloud_to_local', cloud, self], ['local_to_local', self, 'https://second.example/api'],
  ['local_to_cloud', self, cloud], ['webhook_only', self, self]
]) {
  const config = configuration(direction, 'polling', source, target);
  assert.deepEqual(config.allowed_endpoints, [...new Set([source,target])]);
  const plan = planCommands(config, true);
  assert(plan.includes('--direction ' + direction));
  assert(plan.includes('cli export'));
  if (direction === 'local_to_cloud') assert.equal(planCommands(config, false), '');
  const script = launchCommands(config);
  const embedded = script.split("<<'BOTAPI_CONFIG'\n")[1].split('\nBOTAPI_CONFIG\n')[0];
  assert.deepEqual(JSON.parse(embedded), config);
  assert.equal(config.fixture, false);
  assert.equal(config.form_defaults.action, 'polling');
}
for (const url of ['https://u:pw@example.org', self+'/bot123:fixture', self+'?key=x', self+'\nBAD', 'file:///a']) {
  assert.throws(() => configuration('cloud_to_local', 'preserve', cloud, url));
}
assert.throws(() => configuration('cloud_to_local', 'polling', cloud, cloud));
