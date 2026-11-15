export function EditorConversation({ messages, onReuse }: { messages: any[]; onReuse: (text: string) => void }) {
  if (!messages.length) return null;
  return <details className="editor-conversation"><summary>Edit conversation · {messages.length}</summary>
    <div className="conversation-messages">{messages.map(message => <article key={message.id}>
      <div className="conversation-request">{message.prompt || 'Earlier edit request'}</div>
      <p>{message.explanation}</p>
      <small>{message.provider === 'local' ? 'Local AI' : message.provider === 'chatgpt' ? 'ChatGPT' : 'OpenAI API'} · {message.status}
        {message.applied_revision != null ? ` · applied at revision ${message.applied_revision}` : ''}</small>
      {message.prompt && <button onClick={() => onReuse(message.prompt)}>Use request again</button>}
    </article>)}</div>
  </details>;
}
