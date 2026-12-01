# Gaze-Privacy
Protótipo de privacidade visual com rastreamento ocular em tempo real via webcam usando visão computacional clássica (Python, OpenCV e WebSockets).

## Declaração sobre Uso de Rede Neural e Checkpoints

Este projeto não utiliza redes neurais (Deep Learning). Por esse motivo, não há treinamento de rede nem arquivos externos de pesos ou checkpoints (como `.pt`, `.h5` ou `.onnx`) para download.

Toda a solução foi desenvolvida com técnicas de Visão Computacional Clássica usando Python, OpenCV e NumPy:

- **Detecção facial:** utiliza o classificador clássico Haar Cascade (`haarcascade_frontalface_default.xml`), baseado no algoritmo de Viola-Jones. Esse arquivo XML já vem embutido na própria biblioteca `opencv-python` e é carregado automaticamente via `cv2.data.haarcascades`, sem necessidade de baixar arquivos externos.
- **Rastreamento da íris e filtragem:** feito por recorte proporcional da região dos olhos, equalização local de contraste (CLAHE), suavização gaussiana, convolução com kernel circular, limiarização por percentil, momentos de imagem, filtro de mediana e filtro One Euro.

A escolha pela abordagem clássica teve como objetivo manter o processamento leve, funcionando em tempo real apenas na CPU e em webcams comuns, sem depender de GPU.

## Declaração de Uso de IA Generativa (IAGen)

Este projeto foi desenvolvido com auxílio de Inteligência Artificial Generativa.

- **Ferramenta utilizada:** Google Gemini;
- **Como a ferramenta foi empregada:** A IAGen foi usada como apoio na implementação e no refinamento iterativo do código, especificamente na estruturação da comunicação assíncrona via WebSocket, na implementação do filtro One Euro, nos ajustes da calibração em 5 pontos e auxiliou pontualmente na construção da interface web (`index.html`/`css`/`js`).
- **Validação e entendimento:** Todo o código gerado foi executado localmente em webcam real, testado em diferentes condições de iluminação, ajustado em seus parâmetros e estudado linha a linha.

### Principais prompts empregados

Os prompts abaixo resumem a sequência de desenvolvimento do protótipo.

O desenvolvimento foi feito de forma iterativa, solicitando à IAGen sugestões de implementação, pontos de integração no código e instruções de uso a cada etapa:

1. **Estrutura inicial de visão computacional (Python + OpenCV):**
   > *"Quero criar um protótipo leve de privacidade visual que rastreia o olhar usando apenas webcam comum, Python, OpenCV e NumPy, sem usar redes neurais pesadas para rodar bem na CPU. Pode me sugerir um código inicial para detectar o rosto, recortar a região dos olhos e localizar o centro da íris/pupila de forma mais robusta contra sombras e cílios, explicando onde vai cada parte e como executar?"*

2. **Efeito de desfoque e faixa nítida de leitura (CSS + JS):**
   > *"Fiz a base do frontend (conforme arquivos enviados) com um documento de texto e a barra superior montada, mas não sei como fazer o efeito de deixar a tela toda embaçada e abrir apenas uma faixa horizontal nítida que acompanha a posição Y do olhar (e embaçar tudo quando bloquear). Como faço esse recorte dinâmico no CSS e no JavaScript sem impedir a rolagem da página? Me mostra um exemplo de código e onde encaixar no meu HTML/CSS/JS."*

3. **Estabilização da faixa de leitura (histerese e LERP):**
   > *"O efeito de embaçado e a faixa de leitura funcionaram, mas a faixa fica tremendo na vertical enquanto leio a mesma linha. Como resolvo isso?"*

4. **Mini-mapa 2D:**
   > *"Me ajude a construir um mini-mapa 2D pequeno no canto para visualizar o ponto do olhar? Me diga como fazer."*
  
5. **Refinamento da detecção da íris e filtro de tremor no Python:**
   > *"Já estou capturando a webcam com OpenCV, detectando o rosto com Haar Cascade e recortando as ROIs dos olhos, mas o threshold simples está puxando muito ruído de cílios e o sinal treme bastante. Como melhorar a localização do centro da íris usando visão clássica (kernel circular, percentil e momentos) e aplicar um filtro passa-baixa adaptativo (One Euro) com mediana para estabilizar sem atrasar a resposta? Pode indicar o código e onde inserir no meu loop?"*

6. **Integração via WebSocket e calibração em 5 pontos:**
   > *"Agora preciso conectar meu script do OpenCV com a página HTML em tempo real sem travar a câmera, e adicionar uma calibração em 5 pontos (centro, topo, base, esquerda e direita) para mapear o olhar proporcionalmente à tela e detectar quando saio das bordas. Como monto o servidor WebSocket em thread separada com `Lock` e a função de mapeamento por partes no Python, junto com o fluxo de calibração no JS?"*
