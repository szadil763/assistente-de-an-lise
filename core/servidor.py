"""Modo servidor: o app roda num servidor e a analista acessa pelo navegador.

Ligado por ASSISTENTE_SERVIDOR=1 (o Docker já liga). Nesse modo:
- a senha é obrigatória e vem da variável ASSISTENTE_SENHA (criada na primeira partida);
- a transcrição roda em segundo plano no servidor (core/trabalhos.py);
- os recursos de instalador (atualizar o app, Ollama local, Tailscale) ficam escondidos.
"""

from __future__ import annotations

import os

from . import acesso


def modo_servidor() -> bool:
    return os.environ.get("ASSISTENTE_SERVIDOR") == "1"


def whisper_padrao() -> str:
    return os.environ.get("ASSISTENTE_WHISPER", "small")


def garantir_senha() -> bool:
    """Cria a senha a partir de ASSISTENTE_SENHA se ainda não existir. Devolve True se criou.

    Para trocar a senha depois: apague o arquivo acesso.json do volume de dados ou rode
    `python -m core.servidor trocar-senha` dentro do contêiner.
    """
    if acesso.senha_definida():
        return False
    senha = os.environ.get("ASSISTENTE_SENHA", "")
    if not senha:
        return False
    acesso.definir_senha(senha)  # levanta ValueError se tiver menos de 8 caracteres
    return True


def trocar_senha() -> None:
    acesso.pedir_senha_no_terminal()


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["trocar-senha"]:
        trocar_senha()
    else:
        try:
            print("Senha criada." if garantir_senha() else "Senha já existia (ou ASSISTENTE_SENHA vazia).")
        except ValueError as e:
            print(f"ASSISTENTE_SENHA inválida: {e}")
            sys.exit(1)
