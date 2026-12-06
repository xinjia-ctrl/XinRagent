import re
import httpx
from app.rag.retrieve import RetrievedChunk

class WebSearchChannel:
    name = 'web'
    def __init__(self, api_key, transport=None):
        self.api_key, self.transport = api_key, transport
    async def search(self, context):
        if not self.api_key or context.top_k <= 0:
            return []
        async with httpx.AsyncClient(timeout=10, transport=self.transport) as client:
            response = await client.get('https://ydc-index.io/v1/search', params={
                'query': context.query, 'count': min(context.top_k, 20),
            }, headers={'X-API-Key': self.api_key})
            response.raise_for_status()
        results = response.json().get('results', {})
        chunks, seen = [], set()
        for item in results.get('web', []) + results.get('news', []):
            url = item.get('url', '')
            if not url.startswith(('https://', 'http://')) or url in seen:
                continue
            seen.add(url)
            content = '\n'.join([item.get('title', ''), item.get('description', ''),
                                  *item.get('snippets', []), '来源: ' + url])
            chunks.append(RetrievedChunk(url, content, 1/(len(chunks)+1), {'channel':'web','url':url}))
        return chunks[:context.top_k]

class GraphSearchChannel:
    name = 'graph'
    def __init__(self, url, api_key='', transport=None):
        self.url, self.api_key, self.transport = url, api_key, transport
    async def search(self, context):
        if not self.url or context.top_k <= 0:
            return []
        headers = {'X-API-Key':self.api_key} if self.api_key else {}
        async with httpx.AsyncClient(timeout=10, transport=self.transport) as client:
            response = await client.post(self.url.rstrip('/')+'/query', headers=headers, json={
                'query':context.query, 'mode':'mix', 'top_k':context.top_k,
                'only_need_context':True, 'include_references':True, 'include_chunk_content':True,
            })
            response.raise_for_status()
        body = response.json()
        scopes = {i.collection_name for i in context.intents or [] if i.is_knowledge and i.collection_name}
        chunks = []
        for rank, ref in enumerate(body.get('references') or []):
            path = ref.get('file_path', '')
            source = re.fullmatch(r'(.+)_(\d+)(?:\.[A-Za-z0-9]+)*', path.rsplit('/',1)[-1])
            if scopes and (source is None or source[1] not in scopes):
                continue
            content = ref.get('content', [])
            content = '\n'.join(content) if isinstance(content, list) else str(content)
            if not content.strip():
                continue
            chunks.append(RetrievedChunk('graph:'+str(ref.get('reference_id',rank)), content, 1/(rank+1), {
                'channel':'graph', 'filePath':path, 'collectionName':source[1] if source else None,
                'docId':source[2] if source else None,
            }))
        if not chunks and not scopes and not body.get('references') and body.get('response'):
            chunks.append(RetrievedChunk('graph:context', body['response'], 1, {'channel':'graph'}))
        return chunks[:context.top_k]
