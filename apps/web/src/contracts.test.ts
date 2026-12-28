import {describe, expect, it} from 'vitest';
import Ajv2020 from 'ajv/dist/2020';
import schema from '../../../packages/contracts/schemas/capabilities-v1.json';
import example from '../../../packages/contracts/examples/capabilities-v1.json';

describe('capabilities contract', () => {
  it('accepts the shared example and rejects invalid versions and duplicate capabilities', () => {
    const validate = new Ajv2020({strict:true}).compile(schema);
    expect(validate(example)).toBe(true);
    expect(validate({...example, schemaVersion:'2.0.0'})).toBe(false);
    expect(validate({...example, capabilities:['history','history']})).toBe(false);
    expect(validate({...example, unexpected:true})).toBe(false);
  });
});
