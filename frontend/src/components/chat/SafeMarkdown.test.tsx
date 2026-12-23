import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { SafeMarkdown } from './SafeMarkdown';

describe('SafeMarkdown', () => {
  it('removes raw HTML, script payloads, remote images and unsafe URL schemes', () => {
    const payload = '<img src=x onerror="alert(1)"><script>alert(1)</script> [click](javascript:alert(1)) ![track](https://attacker.test/pixel)';
    const html = renderToStaticMarkup(<SafeMarkdown>{payload}</SafeMarkdown>);
    expect(html).not.toContain('<script');
    expect(html).not.toContain('<img');
    expect(html).not.toContain('onerror');
    expect(html).not.toContain('javascript:');
    expect(html).not.toContain('attacker.test');
  });

  it('escapes malicious timeline text rendered as a text node', () => {
    const maliciousEvent = '<svg onload="alert(1)">event</svg>';
    const html = renderToStaticMarkup(<pre>{JSON.stringify({ message: maliciousEvent })}</pre>);
    expect(html).not.toContain('<svg');
    expect(html).toContain('&lt;svg');
  });
});
