# Nutrition: medições e confirmação de alterações

Use control.py start e o build atual. Somente banco descartável e dados fictícios.

1. Abra Nutrition. Progress mantém só gráficos. Confira mobile e desktop sem overflow.
2. Abra + Registrar peso ou cintura. Não há seletor de unidade, checkbox de correção/suspeita, fonte, observação ou link de exportação. Peso e Cintura são opções de Medição. O formulário tem apenas Medição, Data e Valor. Cintura identifica a altura do umbigo. Não há blocos Perfil e referências ou Limites e próximos dados.
3. Registre 80,5 kg na data local. Espere confirmação e formulário fechado.
4. Reabra e envie 81 kg no mesmo dia. O diálogo deve mostrar o valor vigente de 80,5 e o novo 81, com data. Manter valor atual não pode mudar o banco nem criar revisão.
5. Envie novamente e confirme Alterar medição. Espere 81 kg ativo e o histórico anterior preservado, sem duplicação na média.
6. Registre cintura 100 cm no umbigo. Tente 99 cm no mesmo dia, confira o valor 100 no diálogo e cancele. A cintura deve continuar 100.
7. Recarregue e confira a persistência. Após validar X-Verification-Instance, leia SQLite/API. Espere dois valores ativos e três revisões. Guarde prova de cancelamento antes da confirmação.
8. Teste de serviço deve cobrir confirmação antiga após edição por outra aba. O valor novo precisa ser apresentado e confirmado de novo. Valores impossíveis continuam recusados.
9. Preserve screenshots, checks e SQL em evidence. Use control.py stop para remover scratch.

Para esse contrato execute testes nutricionais, de medições/API e frontend. Não rodar suíte Python completa automaticamente. Emulação não comprova o iPhone físico. Não há execução do Ollama neste fluxo.
