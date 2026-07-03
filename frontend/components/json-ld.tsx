// Server-safe JSON-LD injector. Structured data is read by classic crawlers
// and by AI/RAG crawlers (Bing, Perplexity, ChatGPT via Bing), so keep it on
// every public page even where Google shows no rich result for it.
export function JsonLd({ data }: { data: object }) {
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data) }}
    />
  );
}
