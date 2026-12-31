CLMSOUNDS — IR BANK v1.0
========================
Este kit contém a classificação preliminar do inventário recebido (CSV e JSON)
e um script para construir o banco local a partir dos arquivos originais no Mac.

1. Extraia a pasta CLMSOUNDS_IR_Bank_Kit em Downloads.
2. No Terminal:
   cd ~/Downloads/CLMSOUNDS_IR_Bank_Kit
   python3 build_ir_bank.py
3. Abra o banco:
   open "$HOME/Library/Application Support/CLMSOUNDS/IRBank/v1.0"

O script procura os originais em:
~/Library/CloudStorage/Source/CLMSOUNDS/CLMSoundsproj/IRs

Se estiverem em outro lugar, use --source "/caminho/IRs".
Por padrão, o banco cria links simbólicos sem duplicar nem apagar os originais.
Os links dependem da permanência dos originais no mesmo local.
Use --mode copy para cópias físicas ou --mode index para apenas metadados.
Se já existir o banco, passe --output "/outro/caminho" (não sobrescreve).

Classificação por nomes de arquivos, não por medições verificadas:
01_Amplificadores: 2 candidatos DI Ampeg SVT.
02_Gabinetes_Altofalantes: 969 (802 guitarra, 143 combos/microfonados, 24 baixo).
03_Microfones: 2173 respostas espaciais de arrays, não emulações individuais.
04_Ambientes: 1098 WAV + 44 AEIR Altiverb (formato proprietário).
05_Revisao: 229 (167 modeladores e 62 de tipo indeterminado).
Total: 4515 candidatos. Nenhuma licença comercial aprovada.

O script gera catalog.csv, catalog.json, inventory.json, summary.json,
license_documents.json e errors.json locais, inspeciona cabeçalhos WAV e
calcula SHA-256. Não valida a autenticidade da captura nem executa testes
auditivos. Não converte AEIR, não abre ZIPs internos e não altera o GitHub.
Não publique nem distribua arquivos antes de verificar as licenças.
