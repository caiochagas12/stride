# Evidências sobre perda de gordura

Esta pesquisa fica fora do banco pessoal de treinos e ainda não participa das
decisões automáticas do JHONY.

O arquivo local `research/fat_loss_evidence.sqlite` armazena fontes, afirmações
permitidas, população, intervenção, resultado e limite de cada fonte. O arquivo
`research/fat_loss_evidence.md` é a cópia legível da mesma base.

Para criar ou atualizar os dois arquivos:

```powershell
.\.venv\Scripts\python.exe scripts\build_fat_loss_evidence.py
```

Para conferir a base existente sem alterá-la:

```powershell
.\.venv\Scripts\python.exe scripts\build_fat_loss_evidence.py --check
```

O recorte exclui artigos cuja intervenção usa esteroides anabolizantes. Ele não
prova que nenhum participante de todo estudo já usou substâncias fora do estudo.

As afirmações não viram prescrição. Antes de uma fonte entrar na biblioteca ativa
do JHONY, precisamos definir qual decisão ela pode apoiar, quais dados do aluno
serão necessários e qual condição obriga o JHONY a dizer que ainda não há dados.
