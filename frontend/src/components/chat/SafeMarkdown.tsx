import React from 'react';
import ReactMarkdown, { type Components, type Options } from 'react-markdown';

type SafeMarkdownProps = Omit<Options, 'components' | 'urlTransform'> & {
  components?: Components;
};

function safeUrlTransform(url: string): string {
  const trimmed = url.trim();
  if (/^(https?:|mailto:)/i.test(trimmed) || /^(\/|#|\.\/|\.\.\/)/.test(trimmed)) {
    return trimmed;
  }
  return '';
}

/** Markdown renderer for model and user text. Raw HTML, remote images and unsafe URL schemes are disabled. */
export function SafeMarkdown({ components, ...props }: SafeMarkdownProps) {
  return (
    <ReactMarkdown
      {...props}
      skipHtml
      urlTransform={safeUrlTransform}
      components={{ ...components, img: () => null }}
    />
  );
}

