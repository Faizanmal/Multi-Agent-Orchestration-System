'use client';

import { lazy, Suspense } from 'react';

interface HighlightedCodeProps {
  language: string;
  code: string;
  className?: string;
}

const HighlightedCode = lazy(async () => {
  const [{ Prism }, { oneDark }] = await Promise.all([
    import('react-syntax-highlighter'),
    import('react-syntax-highlighter/dist/esm/styles/prism'),
  ]);

  return {
    default: ({ language, code, className }: HighlightedCodeProps) => (
      <Prism style={oneDark} language={language} PreTag="div" className={className || 'rounded-md text-sm'}>
        {code}
      </Prism>
    ),
  };
});

export function CodeHighlighter({ language, code, className }: HighlightedCodeProps) {
  return (
    <Suspense fallback={<pre className="rounded-md bg-muted p-3 text-sm"><code>{code}</code></pre>}>
      <HighlightedCode language={language} code={code} className={className} />
    </Suspense>
  );
}
