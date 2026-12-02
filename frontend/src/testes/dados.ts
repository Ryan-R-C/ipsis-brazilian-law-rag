// Respostas falsas da API com frases inventadas (sem texto de lei, RN-806).
import type { Citacao, DispositivoDetalhe, RespostaBase, RespostaVerificar } from "../api";

export const AVISO_RESULTADOS =
  "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento esteja correto. A responsabilidade pela peça é de quem a assina.";

export const BASE: RespostaBase = {
  data_base: "2026-11-30",
  diplomas: [{ id: "XX", nome: "Diploma X", url: "https://fonte.example/x", data_coleta: "2026-11-30" }],
  estados: [],
  aviso_resultados: AVISO_RESULTADOS,
  aviso_privacidade: "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM Provedor.",
  limite_caracteres: 60,
  perguntar_disponivel: false,
  extracao_llm: false,
  aviso_llm: "O modo Perguntar está desligado: aviso sintético.",
};

const disp = (id: string, escrito: string, texto: string): DispositivoDetalhe => ({
  id,
  escrito,
  diploma: "Diploma X",
  status: "VIGENTE",
  url_fonte: "https://fonte.example/x",
  linhas: [{ id, rotulo: "Art. 2º", texto, nivel: 0 }],
  linhas_omitidas: 0,
});

// "A art. 1 do XX “o gato azul”. B art. 9 do XX. C o XX. D art. 3 do XX “a raposa”."
export const TEXTO = "A art. 1 do XX “o gato azul”. B art. 9 do XX. C o XX. D art. 3 do XX “a raposa”.";
const pos = (s: string) => TEXTO.indexOf(s);

const base = (trecho: string, extra: Partial<Citacao>): Citacao => ({
  inicio: pos(trecho),
  fim: pos(trecho) + trecho.length,
  trecho,
  metodo_extracao: "REGRA",
  estado: "CONFERIDA",
  rotulo: "",
  erros: [],
  avisos: [],
  explicacao: "Explicação sintética.",
  dispositivo: null,
  correcao: null,
  candidatos: [],
  ...extra,
});

export const RESULTADO: RespostaVerificar = {
  data_base: "2026-11-30",
  resumo: { CONFERIDA: 0, CORRIGIDA: 2, DIVERGENTE: 1, FORA_DA_BASE: 0, REFERENCIA_GENERICA: 1 },
  texto_corrigido: "texto corrigido sintético",
  citacoes: [
    base("art. 1 do XX", {
      estado: "CORRIGIDA",
      erros: [{ codigo: "T3", nome: "Número trocado" }],
      explicacao: "Pelo texto citado, o dispositivo é o art. 2 do XX.",
      dispositivo: disp("XX:art2", "art. 2º do XX", "o gato azul pula o muro"),
      correcao: {
        original: "art. 1 do XX",
        novo: "art. 2º do XX",
        motivo: "T3",
        dispositivo_id: "XX:art2",
        inicio: pos("art. 1 do XX"),
        fim: pos("art. 1 do XX") + "art. 1 do XX".length,
      },
    }),
    base("art. 9 do XX", {
      estado: "DIVERGENTE",
      erros: [{ codigo: "T2", nome: "Dispositivo inexistente" }],
      candidatos: [disp("XX:art8", "art. 8º do XX", "a coruja parda observa a lua")],
    }),
    base("XX", { inicio: pos("o XX") + 2, fim: pos("o XX") + 4, estado: "REFERENCIA_GENERICA" }),
    base("art. 3 do XX", {
      estado: "CORRIGIDA",
      erros: [{ codigo: "T5", nome: "Texto citado divergente" }],
      dispositivo: disp("XX:art3", "art. 3º do XX", "a raposa vermelha"),
      correcao: {
        original: "a raposa",
        novo: "a raposa vermelha",
        motivo: "T5",
        dispositivo_id: "XX:art3",
        inicio: pos("a raposa"),
        fim: pos("a raposa") + "a raposa".length,
      },
    }),
  ],
};
