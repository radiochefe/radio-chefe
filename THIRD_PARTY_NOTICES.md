# Créditos e avisos de terceiros

## Crew Chief V4 — MIT License, © 2019-2024 Britton IT Ltd

O Rádio Chefe adapta (reescrevendo em Python, sem copiar código) a lógica e os dados do
**Crew Chief V4**, de Jim Britton e colaboradores:

- Código: https://gitlab.com/mr_belowski/CrewChiefV4
- Site: https://thecrewchief.org

Partes adaptadas: layout da memória compartilhada do AMS2, cálculos de combustível,
previsão de desgaste de pneus, benchmark de pit e previsão de posição na saída,
mapeamento de curvas (`trackLandmarksData.json`), detecção de trechos difíceis,
priorização de mensagens, formato de comandos de voz e macros de teclas.
O texto completo da licença está no arquivo `LICENSE`.

## Bibliotecas e modelos (usados como dependências, não incluídos no repositório)

Lista atualizada conforme cada dependência entra no projeto.

| Componente | Uso | Licença |
|---|---|---|
| Vosk + modelo `vosk-model-small-pt` | Reconhecimento de voz offline | Apache 2.0 |
| Piper + voz pt_BR | Síntese de voz offline | ver o model card de cada voz |
| Silero VAD | Detecção de voz humana | MIT |
