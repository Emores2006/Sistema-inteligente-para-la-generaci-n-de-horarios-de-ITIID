"""Cliente local sin dependencias adicionales; nunca ejecuta código del modelo."""
import json
from urllib.request import Request, urlopen
from urllib.error import URLError

class Ollama:
    def __init__(self, modelo='llama3.1:8b', contexto=4096, timeout=180):
        self.modelo, self.contexto, self.timeout = modelo, contexto, timeout
        self.ultimo = {}
        self.url = 'http://127.0.0.1:11434'

    def _request(self, path, data=None, timeout=None):
        req = Request(self.url + path, data=None if data is None else json.dumps(data).encode(), headers={'Content-Type':'application/json'})
        try:
            with urlopen(req, timeout=self.timeout if timeout is None else timeout) as r:
                return json.load(r)
        except (URLError, TimeoutError, OSError) as e:
            raise RuntimeError(f'Ollama no respondió: {e}') from e

    def modelos(self):
        return [m['name'] for m in self._request('/api/tags', timeout=5)['models']]

    def chat(self, sistema, usuario, estructurado=True, timeout=None):
        self.ultimo = {}
        data = {'model':self.modelo,'stream':False,'messages':[{'role':'system','content':sistema},{'role':'user','content':json.dumps(usuario,ensure_ascii=False)}], 'options':{'temperature':0 if estructurado else 0.2,'num_ctx':self.contexto}}
        if estructurado: data['format']=estructurado if isinstance(estructurado,dict) else 'json'
        r = self._request('/api/chat', data, timeout)
        self.ultimo = {k:r.get(k) for k in ('done_reason','prompt_eval_count','eval_count','total_duration')}
        self.ultimo['contenido'] = r.get('message',{}).get('content','')
        if r.get('done_reason') == 'length': raise ValueError('Respuesta truncada; reduce la instancia o aumenta el contexto.')
        contenido = r['message']['content']
        return json.loads(contenido) if estructurado else contenido
