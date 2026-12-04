# Guia de design do ProAPS

O portal web do ProAPS adapta o design system do PequiMed à rotina da equipe da UBS. Estes padrões se aplicam ao desktop a partir de 901 px. As telas simuladas de telefone, mensageiro e SMS usam seus próprios estilos.

As medidas e a paleta estão em [tokens.css](../frontend/src/tokens.css). A composição do portal está em [desktop.css](../frontend/src/desktop.css) e os controles compartilhados estão em [controls.tsx](../frontend/src/controls.tsx) e [components.tsx](../frontend/src/components.tsx).

## Cores

| Uso | Tema claro | Tema escuro |
| --- | --- | --- |
| Fundo da página | `#F6F5F3` | `#141714` |
| Superfície de card | `#FFFFFF` | `#1D211D` |
| Texto principal | `#121212` | `#F1F3EE` |
| Texto de apoio | `#5C5E63` | `#BEC5BA` |
| Ação principal e destaque | `#005BAA` | `#82BDFF` |
| Fundo de seleção | `#E8F1FA` | `#233A50` |
| Texto da demonstração | `#595F68` | `#B9BEC5` |
| Fundo da demonstração | `#EFF0F2` | `#282D32` |

O azul `#005BAA` segue a especificação RGB da marca do SUS. No tema escuro, o azul mais claro mantém o contraste. Use os tons de demonstração em controles de ensaio, modelos de CSV e avisos sobre dados sintéticos. Use verde, âmbar e vermelho com rótulos que identifiquem o estado ou o nível de risco. [Manual de Identidade Visual do SUS, seção 1.05](https://www.gov.br/saude/pt-br/centrais-de-conteudo/manual-de-marcas/sus/idv/%40%40download/file#page=9)

## Tipografia e espaçamento

- Use **Inter Variable**, com peso 400 para leitura, 450 para textos de apoio e 500 para títulos, rótulos e ações. Títulos de página usam de 30 a 38 px, títulos de card usam 20 px e campos usam 16 px. Use no mínimo 12 px para textos auxiliares.
- Use números tabulares em indicadores, escores e horários. Alinhe rótulos e bordas dos controles que compartilham uma linha.
- A escala de espaçamento é de 4, 8, 12, 16, 24 e 32 px. Use 16 px entre blocos, 24 px dentro de cards e 18 px entre o cabeçalho e o conteúdo do card.
- Cards e diálogos têm raio de 16 px. Controles comuns têm altura mínima de 48 px e raio de 12 px. Ações compactas têm 34 px e raio de 9 px. Avisos flutuantes têm raio de 14 px.

## Navegação e componentes

- A barra lateral fica fixa ao longo da altura da janela, com 240 px no desktop largo e 208 px até 1190 px. O menu indica a seção atual. A ficha do paciente mantém a Fila Territorial destacada.
- O aviso de protótipo fica no topo da área de conteúdo, ao lado da barra lateral. O login exibe sua versão compacta no cabeçalho.
- Use `Button` para ações, `ActionLink` para navegação com aparência de botão e `DownloadLink` para baixar arquivos. Use `primary` para a ação principal, `secondary` para ações de apoio e `demo` para ações que pertencem ao ensaio.
- A busca na Fila Territorial filtra enquanto a pessoa digita e usa o componente `SearchField`. A busca tem altura de 56 px. Na rota do ACS, **Microárea** e **Buscar paciente** compartilham essa altura. Na fila, a disponibilidade aparece nos indicadores e na agenda.
- Use `PageHeading`, `Badge`, `Notice`, `Empty` e `Modal` nas telas do painel. Dê nome acessível aos controles que têm apenas ícone e mantenha o foco visível na navegação por teclado.

## Movimento

Os botões comprimem levemente ao pressionar. O destaque desliza entre os itens do menu e as abas da ficha. Diálogos e avisos entram com um deslocamento curto e transição de opacidade. As transições rápidas duram 180 ms e as entradas de superfície duram 400 ms. O site respeita a preferência do sistema por movimento reduzido.
