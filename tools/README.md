# Ferramentas autorizadas

## Abertura de aplicativos e sites

A primeira ferramenta disponível está em \`tools/launcher.py\`.

Ela só aceita pedidos explícitos de abertura e usa uma lista fixa de aplicativos:
- Calculadora (\`calc.exe\`)
- Bloco de Notas (\`notepad.exe\`)
- Paint (\`mspaint.exe\`)
- Explorador de Arquivos (\`explorer.exe\`)
- Gerenciador de Tarefas (\`taskmgr.exe\`)
- Navegador padrão (página em branco)

Também aceita alguns sites conhecidos por nome e endereços HTTP/HTTPS fornecidos diretamente.

Regras:
- Nunca usar \`shell=True\`.
- Nunca passar texto do modelo para \`subprocess\`.
- Não aceitar esquemas como \`file:\`, \`javascript:\` ou outros que não sejam HTTP/HTTPS.
- Não executar caminhos ou programas fora da lista fixa.
- Registrar cada tentativa em \`data/actions.jsonl\`.

Novas ferramentas deverão declarar:
- nome e descrição;
- parâmetros validados;
- nível de risco;
- pastas ou aplicativos aos quais têm acesso.

Não adicionar execução irrestrita de terminal, acesso geral a credenciais ou operações destrutivas sem confirmação explícita.
