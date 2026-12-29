# Snapshots dos dados-base

Os snapshots `v*` guardam `teams`, `players`, `coaches`, `stadiums` e `leagues` em JSON Extended, preservando ObjectIds e datas. Snapshots antigos podem não conter `stadiums`.

No diretório `backend`, use:

```powershell
python scripts\export_base.py
python scripts\verify_base.py
python scripts\restore_base.py v20261225T153346Z --confirm
```

A exportação só lê o MongoDB e grava arquivos. A verificação só lê o snapshot. A restauração substitui as coleções que existirem no snapshot após `--confirm`.

O manifesto informa que o conteúdo exportado veio do estado atual do banco e que sua condição pristine não foi verificada. Revise esses dados antes de tratá-los como baseline canônico. Referências a partidas antigas não podem ser validadas porque `matches` não faz parte do snapshot.
