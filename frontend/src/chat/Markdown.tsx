import katex from 'katex'
import { useLayoutEffect, useRef } from 'react'
import Markdown from 'react-markdown'
import remarkMath from 'remark-math'
import 'katex/dist/katex.min.css'

function Formula({ value, display }: { value: string; display: boolean }) {
  const ref = useRef<HTMLSpanElement>(null)
  useLayoutEffect(() => {
    const node = ref.current
    if (!node) return
    try {
      if (value.length > 600) throw new Error('Formula too long')
      katex.render(value, node, {
        displayMode: display,
        trust: false,
        strict: 'error',
        throwOnError: true,
        maxExpand: 100,
        maxSize: 10,
      })
    } catch {
      node.textContent = value
    }
  }, [display, value])
  return <span className="chat-formula" ref={ref} />
}

// The source dialog always shows the unmodified text, including any markup.
export default function AnswerText({ value }: { value: string }) {
  return (
    <div className="chat-markdown">
      <Markdown
        skipHtml
        unwrapDisallowed
        allowedElements={[
          'p',
          'ol',
          'ul',
          'li',
          'strong',
          'em',
          'blockquote',
          'pre',
          'code',
          'br',
          'hr',
        ]}
        remarkPlugins={[remarkMath]}
        components={{
          code({ children, className }) {
            const display = className?.includes('math-display') ?? false
            if (display || className?.includes('math-inline'))
              return <Formula value={String(children).trim()} display={display} />
            return <code>{children}</code>
          },
        }}
      >
        {value}
      </Markdown>
    </div>
  )
}
