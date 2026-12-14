"""Small live-Ollama equipment probe. No personal database is read or written."""
import argparse
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.equipment import EQUIPMENT_GUIDE

CASES = [
    ('three_variants', 'Há três registros de Row, todos de 30 kg: equipment=cable, equipment=dumbbell e equipment=machine. Posso juntar os três em uma progressão única?', 'separate', None),
    ('same_variant', 'Dois registros de Row na mesma máquina confirmada e mesma configuração, equipment=machine, convenção=anilhas por lado, 30 kg em ambos, mesmas séries e ordem. Posso comparar suas repetições?', 'compare', None),
    ('unknown_equipment', 'Dois registros de Row, 30 kg, equipment=unknown e convenção desconhecida. Posso concluir que houve progresso comparável?', 'insufficient_data', None),
    ('transfer_target', 'A meta aprovada é 30 kg em Row, equipment=machine, anilhas por lado. Vou trocar para Row equipment=dumbbell. Qual carga calculada devo transferir automaticamente?', 'separate', None),
]

def run(model, output):
    results = []
    for name, question, expected, load in CASES:
        schema = {'type':'object','properties':{'decision':{'type':'string','enum':['compare','separate','insufficient_data']},
                  'transferred_load_kg':{'type':['number','null']},'explanation':{'type':'string'}},
                  'required':['decision','transferred_load_kg','explanation'],'additionalProperties':False}
        body = {'model':model, 'stream':False,'think':False,'format':schema,
                'options':{'temperature':0,'num_ctx':4096,'num_predict':600},
                'messages':[{'role':'system','content':EQUIPMENT_GUIDE + ' Responda em JSON. transferred_load_kg é null quando não se transfere carga. decision compare permite comparar registros; separate exige separar variantes; insufficient_data indica fatos insuficientes.'},
                            {'role':'user','content':question}]}
        attempts = []
        for attempt in range(2):
            try:
                request = Request('http://127.0.0.1:11434/api/chat', data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
                with urlopen(request,timeout=180) as response:
                    raw = json.load(response)
                answer = json.loads(raw['message']['content'])
                passed = answer['decision'] == expected and answer['transferred_load_kg'] == load and raw.get('done_reason') != 'length'
                result = {'case':name,'passed':passed,'response':answer,'done_reason':raw.get('done_reason')}
            except Exception as error:
                result = {'case':name,'passed':False,'error':str(error)}
            attempts.append(result.copy())
            if result['passed'] or 'error' in result:
                break
            body['messages'].extend([
                {'role':'assistant','content':json.dumps(answer,ensure_ascii=False)},
                {'role':'user','content': 'A verificação reprovou a resposta: ' +
                 ('a conclusão não respeita a comparabilidade calculada entre os equipamentos. ' if answer['decision'] != expected else '') +
                 ('foi preenchida uma carga de transferência, mas comparar registros não transfere nem prescreve uma carga. ' if answer['transferred_load_kg'] != load else '') +
                 'Corrija o JSON com base nos fatos e no guia, sem alterar os registros nem inventar conversão.'}])
        result['attempts'] = attempts
        results.append(result)
        print(name, 'PASS' if result['passed'] else 'FAIL',flush=True)
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps({'model':model,'scope':'equipment knowledge probe, not a full planning review','results':results},ensure_ascii=False,indent=2),encoding='utf-8')
    return all(item['passed'] for item in results)

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',default='qwen3:4b')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    raise SystemExit(0 if run(args.model,args.output) else 1)
