"""Paciente piloto: uma pessoa INVENTADA, com contexto inventado, para o analista testar o app
inteiro sem usar dados de ninguém real. Tudo aqui é fictício."""

from __future__ import annotations

from datetime import date, timedelta

from . import biblioteca, llm, pacientes

CODIGO = "PILOTO-01"
TITULO_OBRA = "[EXEMPLO] Notas sobre culpa, reparação e o complexo de Édipo"

NOME_PACIENTE = "Lúcia Andrade\nLu\nLuzinha"
OUTROS_NOMES = "Helena = mãe\nRogério = marido\nClara = filha\nColégio Santa Luzia = escola\nSão Carlos = cidade natal"

SESSAO_ATUAL = "4"

# Resumos das 3 sessões anteriores (o que o analista teria aprovado e salvo na memória).
ANTERIORES = [
    (21, "1", "Procurou análise por cansaço e ansiedade no trabalho como professora. Descreveu-se como "
              "\"a que resolve tudo para todo mundo\". Mencionou a mãe, [MÃE], de modo breve e logo mudou de assunto. "
              "Combinado: sessões semanais, às terças."),
    (14, "2", "Falou do casamento: o marido, [MARIDO], \"é bom, mas quase não conversa\". Relatou insônia nas "
              "noites de domingo. Lembrou que na infância ficava em silêncio para não incomodar a mãe, "
              "que \"vivia cansada\". Em aberto: o que a faz calar."),
    (7, "3", "Trouxe a filha, [FILHA], que começou a ter dor de barriga antes da escola. Disse que sente culpa "
             "por \"não estar presente o bastante\". Associou a culpa a um episódio em que a mãe adoeceu e ela, "
             "aos 9 anos, achou que a causa era seu mau comportamento. Em aberto: a visita da mãe marcada para o mês seguinte."),
]

# Sessão atual: transcrição bruta, COM nomes (é o que a anonimização deve tratar). Sem identificar quem fala.
TRANSCRICAO = """[00:04] Boa tarde. Pode ficar à vontade.
[00:09] Obrigada. Então, a minha mãe chega na sexta. A Helena vem passar quinze dias lá em casa.
[00:21] E eu já estou desde segunda sem dormir direito. Acordo de madrugada pensando em arrumar a casa inteira.
[00:35] Parece que ela vai inspecionar. Eu sei que é bobagem, a Helena nunca disse nada disso.
[00:48] Mas eu me vejo limpando o quarto de hóspedes duas vezes. Duas, Lúcia, eu disse para mim mesma.
[01:02] Hum. Você se chamou pelo nome inteiro.
[01:07] É. Lúcia Andrade, parece nome de bronca. Era assim que ela me chamava quando eu aprontava.
[01:22] Aprontava como?
[01:26] Nada demais. Uma vez eu derrubei um vaso, em São Carlos. Eu devia ter uns oito anos. Ela ficou três dias sem falar comigo.
[01:44] Três dias. E eu ficava rondando a porta do quarto dela, tentando ser boazinha.
[01:57] Pouco depois ela ficou doente. Eu tinha certeza de que era por causa do vaso.
[02:10] Isso apareceu na sessão passada, essa ideia de ser a causa.
[02:16] Pois é. Eu falei e depois me senti ridícula. Como é que uma criança de oito, nove anos acha isso.
[02:30] Mas a sensação é a mesma agora. Se a minha mãe vem e o clima fica ruim, a culpa é minha.
[02:44] E o Rogério? Ele não diz nada, claro. Ele só fala: relaxa, Lu, é a sua mãe.
[02:55] Como se fosse simples. Dá vontade de gritar. Mas eu não grito. Eu arrumo.
[03:08] Você arruma.
[03:11] Arrumo. E a Clara fica olhando. Ontem ela perguntou por que eu estava com cara de brava.
[03:24] Eu não estava brava. Estava com medo. Mas não sei dizer isso para ela.
[03:38] A professora dela, lá no Colégio Santa Luzia, mandou um bilhete dizendo que ela anda quieta.
[03:50] Quieta. Igual eu era. Aí me deu um aperto.
[04:03] Tive um sonho esta semana. Eu estava na casa de São Carlos e a água subia pelo chão da sala.
[04:17] Eu tentava secar com um pano pequeno, e minha mãe, na porta, só olhando, sem falar.
[04:31] Acordei suada. A água não era suja. Era limpa, até bonita. Mas eu precisava secar de qualquer jeito.
[04:46] Água limpa, e mesmo assim precisava secar.
[04:52] É. Não sei por quê. Deve ser a ansiedade.
[05:02] Talvez. E o pano pequeno?
[05:08] Pequeno demais, né. Nunca daria conta. Mas eu continuava.
[05:20] Sabe o que é engraçado? Eu queria que ela dissesse alguma coisa. Qualquer coisa. Até uma bronca.
[05:34] Qualquer coisa menos o silêncio.
[05:39] É. O silêncio é pior. Pelo menos a bronca é dela comigo, é um contato.
[05:52] Hoje de manhã quase liguei para ela para pedir que adiasse a viagem. Não liguei.
[06:03] Fiquei com vergonha de ter 38 anos e querer adiar a visita da mãe.
[06:15] Vergonha.
[06:18] Vergonha e culpa. As duas juntas. Parece que eu não posso nem ter vontade de que ela não venha.
[06:32] Mas eu tenho. Isso é novo, eu falar isso em voz alta.
[06:41] É novo.
[06:45] E depois da culpa vem uma coisa estranha, um alívio pequeno. Como se eu tivesse dito uma coisa proibida e nada tivesse caído em cima de mim.
[07:02] Nada caiu em cima de você.
[07:06] Nada. O teto está no lugar. Rindo aqui, mas é isso.
[07:18] Vamos combinar de pensar nessa visita antes de sexta? Ainda temos a sessão de terça que vem.
[07:27] Podemos. Eu queria entender por que eu arrumo em vez de dizer.
[07:36] Fica para a próxima. Por hoje, vamos parando.
"""

NOTAS = (
    "Retorno claro do tema da culpa e do silêncio da mãe como castigo. O sonho da água limpa que precisa ser "
    "seca parece ligar a necessidade de reparar à ausência de resposta da mãe. A paciente nomeou pela primeira "
    "vez o desejo de que a mãe não viesse. Observei vergonha seguida de alívio. Atenção: a filha repete o "
    "'ficar quieta'. Combinar a sessão de terça antes da visita da mãe."
)

FINALIDADE_LAUDO = "Solicitação da escola da filha, para acompanhamento de orientação familiar"

OBRA_EXEMPLO = """NOTAS SOBRE CULPA, REPARAÇÃO E O COMPLEXO DE ÉDIPO (texto de exemplo, escrito para testar o app)

A culpa não nasce apenas da proibição. Em muitas crianças, ela aparece quando o desejo de afastar a mãe, ou de que a mãe desapareça, convive com um amor intenso por ela. O sentimento de ter machucado quem se ama pode ser tão forte que a criança passa a acreditar que é a causa de qualquer doença ou tristeza do adulto. Essa crença, mantida em silêncio, pode atravessar a vida adulta e reaparecer diante de visitas, cobranças e silêncios.

Quando a culpa se torna insuportável, a criança tenta reparar. A reparação pode assumir a forma de arrumar, limpar, agradar e cuidar de todos. Ela alivia por um momento, mas não resolve, pois a tarefa de reparar nunca termina: o pano é sempre pequeno diante da água que sobe.

O silêncio de um adulto importante costuma ser vivido como punição mais dura do que a repreensão. A bronca ainda é uma forma de contato; o silêncio deixa a criança sozinha com a própria fantasia. Muitas vezes a pessoa adulta ainda prefere ser repreendida a ser ignorada.

Nas primeiras relações triangulares, o amor e a rivalidade circulam entre mãe, pai e criança. Quando um dos pais é visto como frágil ou cansado, a criança pode renunciar à própria raiva para protegê-lo, e o resultado é uma criança quieta, que resolve tudo sozinha. Admitir em voz alta o desejo proibido, e perceber que nada desaba, é com frequência um momento importante do trabalho analítico.

Os sonhos com água, casas e cômodos da infância costumam reunir a lembrança do cuidado materno e a angústia de não dar conta dele. A água limpa que precisa ser enxugada pode indicar que o conteúdo em si não é ameaçador; é a necessidade de controlá-lo que pesa.
"""


def preencher_estado(estado) -> None:
    """Preenche os campos do app (session_state) e grava na memória as 3 sessões anteriores."""
    hoje = date.today()
    for dias, n, resumo in ANTERIORES:
        pacientes.salvar_sessao(CODIGO, n, (hoje - timedelta(days=dias)).strftime("%Y-%m-%d"), resumo)
    estado.update(
        {
            "campo_codigo": CODIGO,
            "campo_sessao": SESSAO_ATUAL,
            "campo_data": hoje,
            "transcricao": TRANSCRICAO,
            "duracao": "07:40",
            "campo_nomes_paciente": NOME_PACIENTE,
            "campo_outros_nomes": OUTROS_NOMES,
            "campo_notas": NOTAS,
            "campo_finalidade": FINALIDADE_LAUDO,
        }
    )
    for k in ("transcricao_anon", "relatorio_anon", "sugestoes", "resumo_memoria"):
        estado.pop(k, None)
    for t in ("prontuario", "supervisao", "evolucao", "laudo"):
        estado.pop(f"rascunho_{t}", None)


def adicionar_obra(modelo_busca: str, url: str, progresso=None) -> biblioteca.Obra:
    remover_obra()
    return biblioteca.indexar(
        "obra_exemplo.txt", OBRA_EXEMPLO.encode("utf-8"), TITULO_OBRA, "Autoria fictícia", "Exemplo",
        modelo_busca, url, progresso=progresso,
    )


def remover_obra() -> None:
    for o in biblioteca.listar_obras():
        if o.titulo == TITULO_OBRA:
            biblioteca.remover_obra(o.id)


def remover_tudo() -> None:
    pacientes.apagar_paciente(CODIGO)
    remover_obra()
