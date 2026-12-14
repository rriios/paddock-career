import { useEffect, useState } from "react";
import type { AppCtx } from "../App";
import { del, get, post, type Career } from "../lib/api";
import { native, isTauri } from "../lib/native";
import { useAutoFocus } from "../lib/nav";

export default function LoadCareer({ ctx }: { ctx: AppCtx }) {
  const [lista, setLista] = useState<Career[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [confirmar, setConfirmar] = useState<number | null>(null);
  useAutoFocus(lista?.length);

  const carregar = () => get<Career[]>("/api/careers").then(setLista);
  useEffect(() => {
    carregar();
  }, []);

  const abrir = async (c: Career) => {
    await post(`/api/careers/${c.id}/activate`);
    await ctx.refresh();
    ctx.go({ name: "career" });
  };

  const exportar = async (c: Career) => {
    const dump = await get<unknown>(`/api/careers/${c.id}/export`);
    const nome = `paddock-${c.driver_name.replace(/\s+/g, "-").toLowerCase()}-${c.season_year}.json`;
    const texto = JSON.stringify(dump, null, 2);
    if (isTauri()) {
      const caminho = await native.saveTextFile(nome, texto);
      if (caminho) ctx.toast(`Save exportado em ${caminho}`);
    } else {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([texto], { type: "application/json" }));
      a.download = nome;
      a.click();
    }
  };

  const importar = async () => {
    setErro(null);
    try {
      let texto: string | null = null;
      if (isTauri()) texto = await native.openTextFile();
      else {
        texto = await new Promise<string | null>((res) => {
          const i = document.createElement("input");
          i.type = "file";
          i.accept = ".json";
          i.onchange = () => (i.files?.[0] ? i.files[0].text().then(res) : res(null));
          i.click();
        });
      }
      if (!texto) return;
      const c = await post<Career>("/api/careers/import", JSON.parse(texto));
      await ctx.refresh();
      ctx.toast(`Carreira importada: ${c.driver_name} ${c.season_year}`);
      carregar();
    } catch (e) {
      setErro(e instanceof SyntaxError ? "Arquivo não e um JSON valido." : (e as Error).message);
    }
  };

  const apagar = async (c: Career) => {
    if (confirmar !== c.id) return setConfirmar(c.id);
    await del(`/api/careers/${c.id}`);
    setConfirmar(null);
    await ctx.refresh();
    carregar();
  };

  return (
    <>
      <div className="eyebrow">Carregar carreira</div>
      <h1 className="display page-title">Seus saves</h1>
      <div className="row" style={{ marginBottom: 18 }}>
        <button className="btn primary" data-nav onClick={importar}>Importar arquivo .json</button>
        <button className="btn" data-nav onClick={ctx.back}>Voltar</button>
      </div>
      {erro && <div className="error">{erro}</div>}
      {lista && lista.length === 0 && <p className="muted">Nenhuma carreira salva ainda.</p>}
      {lista?.map((c, i) => (
        <div key={c.id} className="round-card" style={{ gridTemplateColumns: "70px 1fr auto" }}>
          <div className="round-n" style={{ color: c.team?.color }}>#{c.driver_number}</div>
          <div>
            <b style={{ fontSize: 16 }}>{c.driver_name}</b>{" "}
            {c.is_active ? <span className="tag sprint">ativa</span> : null}
            <div className="muted" style={{ fontSize: 13 }}>
              {c.team_name} · {c.season_year} ·{" "}
              {c.finished ? (c.champion ? "Campeão" : "Encerrada") : `Etapa ${c.current_round}/${c.total_rounds}`} ·{" "}
              {c.stats.pontos} pts · {c.stats.vitorias} vitórias · atualizada {c.updated_at.slice(0, 16)}
            </div>
          </div>
          <div className="row">
            <button className="btn primary" data-nav data-autofocus={i === 0 ? true : undefined} onClick={() => abrir(c)}>
              Jogar
            </button>
            <button className="btn" data-nav onClick={() => exportar(c)}>Exportar</button>
            <button className="btn danger" data-nav onClick={() => apagar(c)}>
              {confirmar === c.id ? "Confirmar exclusao" : "Excluir"}
            </button>
          </div>
        </div>
      ))}
    </>
  );
}
