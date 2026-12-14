"""Envia ao OpenBot um aviso de fechamento, sem incluir registros de treino."""
import hashlib
import hmac
import json
import time
from urllib.request import Request, urlopen


def notify_cycle_closed(url, secret, cycle_id, *, now=None):
    """Use o ID estável do ciclo também nas novas tentativas de entrega."""
    body = json.dumps({'type': 'stride.cycle.closed'}, separators=(',', ':')).encode()
    timestamp = str(int(time.time() if now is None else now))
    delivery_id = 'stride-' + hashlib.sha256(cycle_id.encode()).hexdigest()
    signed = f'{timestamp}.{delivery_id}.'.encode() + body
    signature = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    request = Request(url, data=body, headers={
        'Content-Type': 'application/json',
        'X-OpenBot-Timestamp': timestamp,
        'X-OpenBot-Delivery-Id': delivery_id,
        'X-OpenBot-Signature': f'sha256={signature}',
    })
    with urlopen(request, timeout=10) as response:
        if response.status not in (200, 202):
            raise ValueError(f'OpenBot devolveu HTTP {response.status}.')
        return response.status
