// @vitest-environment node
import {describe, expect, it} from 'vitest';
import searchSchema from '../../../packages/contracts/schemas/search-result-v1.json';
import searchExample from '../../../packages/contracts/examples/search-result-v1.json';
import Ajv2020 from 'ajv/dist/2020';
import schema from '../../../packages/contracts/schemas/capabilities-v1.json';
import example from '../../../packages/contracts/examples/capabilities-v1.json';
import planSchema from '../../../packages/contracts/schemas/universe-plan-v1.json';
import planExample from '../../../packages/contracts/examples/universe-plan-v1.json';
import planVector from '../../../packages/contracts/examples/universe-plan-v1-vector.json';
import changeSchema from '../../../packages/contracts/schemas/change-description-v1.json';
import changeExample from '../../../packages/contracts/examples/change-description-v1.json';
import resultSchema from '../../../packages/contracts/schemas/universe-result-v1.json';
import resultExample from '../../../packages/contracts/examples/universe-result-v1.json';
import planV2Schema from '../../../packages/contracts/schemas/universe-plan-v2.json';
import planV2Example from '../../../packages/contracts/examples/universe-plan-v2.json';

describe('search result contract', () => {
  it('preserves large seeds and validates generation budgets', () => {
    const validate = new Ajv2020({strict:true}).compile(searchSchema);
    expect(validate(searchExample)).toBe(true);
    expect(validate({...searchExample, seed: 42})).toBe(false);
    expect(validate({...searchExample, max_candidates: 1001})).toBe(false);
  });
});

describe('capabilities contract', () => {
  it('accepts the shared example and rejects invalid versions and duplicate capabilities', () => {
    const validate = new Ajv2020({strict:true}).compile(schema);
    expect(validate(example)).toBe(true);
    expect(validate({...example, schemaVersion:'2.0.0'})).toBe(false);
    expect(validate({...example, capabilities:['history','history']})).toBe(false);
    expect(validate({...example, unexpected:true})).toBe(false);
  });
});

describe('universe plan contract', () => {
  it('validates the shared plan and rejects unsupported or unbounded inputs', () => {
    const validate = new Ajv2020({strict:true}).compile(planSchema);
    expect(validate(planExample)).toBe(true);
    expect(validate({...planExample, version:'2'})).toBe(false);
    expect(validate({...planExample, base:'A'.repeat(40)})).toBe(false);
    expect(validate({...planExample, operations:[{...planExample.operations[0], mainline:0}]})).toBe(false);
    expect(validate({...planExample, operations:Array(31).fill(planExample.operations[0])})).toBe(false);
  });
  it('matches the shared canonical bytes and digest', async () => {
    const ordered = {
      base:planExample.base,
      operations:planExample.operations.map(({commit, kind, mainline}) => (
        mainline === undefined ? {commit, kind} : {commit, kind, mainline}
      )),
      policy:planExample.policy,
      reference:planExample.reference,
      repository_id:planExample.repository_id,
      version:planExample.version,
    };
    const canonical = JSON.stringify(ordered);
    expect(canonical).toBe(planVector.canonical);
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(canonical));
    const hex = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
    expect(hex).toBe(planVector.sha256);
  });
});

describe('change description contract', () => {
  it('validates the shared example and rejects invalid or oversized data', () => {
    const validate = new Ajv2020({strict:true}).compile(changeSchema);
    expect(validate(changeExample)).toBe(true);
    expect(validate({...changeExample, version:'2'})).toBe(false);
    expect(validate({...changeExample, patch_sha256:'a'.repeat(63)})).toBe(false);
    expect(validate({...changeExample, affected_paths:Array(1001).fill('a')})).toBe(false);
  });
});

describe('universe result contract', () => {
  it('rejects contradictory statuses and invalid versions', () => {
    const validate = new Ajv2020({strict:true}).compile(resultSchema);
    expect(validate(resultExample)).toBe(true);
    expect(validate({...resultExample, status:'conflict'})).toBe(false);
    expect(validate({...resultExample, commit:null})).toBe(false);
    expect(validate({...resultExample, version:'2'})).toBe(false);
  });
});

describe('mixed-operation universe plan contract', () => {
  it('validates the shared v2 example and rejects invalid patch fields', () => {
    const validate = new Ajv2020({strict:true}).compile(planV2Schema);
    expect(validate(planV2Example)).toBe(true);
    expect(validate({...planV2Example, version:'1'})).toBe(false);
    expect(validate({...planV2Example, operations:[{kind:'apply_patch'}]})).toBe(false);
    expect(validate({...planV2Example, operations:[{kind:'apply_patch', patch_base64:'!'}]})).toBe(false);
    const patch = planV2Example.operations[1];
    const pull_request = {provider:'github', verification:'user_asserted', owner:'example',
      repository:'repo', number:1, base:'a'.repeat(40), head:'b'.repeat(40)};
    const operation = {...patch, kind:'apply_pull_request_patch', pull_request};
    expect(validate({...planV2Example, operations:[operation]})).toBe(true);
    expect(validate({...planV2Example, operations:[{...operation,
      pull_request:{...pull_request, verification:'verified'}}]})).toBe(false);
    expect(validate({...planV2Example, operations:[{...operation,
      kind:'apply_squashed_pull_request'}]})).toBe(true);
    expect(validate({...planV2Example, operations:[{kind:'apply_commit_series',
      commits:[{commit:'b'.repeat(40)}]}]})).toBe(true);
    expect(validate({...planV2Example, operations:[{kind:'apply_commit_series',
      commits:[]}]})).toBe(false);
  });
});
