import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import igv from "igv";
import api from "../api/client";
import type { Artifact, Variant } from "../types";

export default function EvidencePage() {
  const { id = "" } = useParams();
  const [variants, setVariants] = useState<Variant[]>([]);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [selected, setSelected] = useState(0);
  const tumorElement = useRef<HTMLDivElement>(null);
  const normalElement = useRef<HTMLDivElement>(null);
  const browsers = useRef<any[]>([]);
  useEffect(() => {
    Promise.all([api.get(`/projects/${id}/variants/`), api.get(`/projects/${id}/`)]).then(([v, p]) => {
      setVariants(v.data.items); setArtifacts(p.data.artifacts);
    });
  }, [id]);
  useEffect(() => {
    const variant = variants[selected];
    if (!variant || !tumorElement.current || !normalElement.current) return;
    let canceled = false;
    async function signed(kind: string, sample: string) {
      const item = artifacts.find((a) => a.kind === kind && a.sample_id === sample && a.pair_id === variant.pair_id);
      if (!item) throw new Error(`缺少 ${sample} 的 ${kind}`);
      return (await api.post(`/artifacts/${item.id}/access/`)).data.url;
    }
    async function load() {
      try {
        const [tb, ti, nb, ni] = await Promise.all([
          signed("tumor_bam", variant.tumor_sample), signed("tumor_bai", variant.tumor_sample),
          signed("normal_bam", variant.normal_sample), signed("normal_bai", variant.normal_sample),
        ]);
        if (canceled) return;
        for (const browser of browsers.current) await browser.dispose();
        browsers.current = []; tumorElement.current!.innerHTML = ""; normalElement.current!.innerHTML = "";
        const locus = `${variant.chrom}:${Math.max(1, variant.pos - 100)}-${variant.pos + 100}`;
        const base = { genome: "hg38", locus, showNavigation: true, showRuler: true };
        const tumor = await igv.createBrowser(tumorElement.current!, { ...base, tracks: [{ name: variant.tumor_sample, type: "alignment", format: "bam", url: tb, indexURL: ti, colorBy: "base", showCoverage: true }] });
        const normal = await igv.createBrowser(normalElement.current!, { ...base, tracks: [{ name: variant.normal_sample, type: "alignment", format: "bam", url: nb, indexURL: ni, colorBy: "base", showCoverage: true }] });
        browsers.current = [tumor, normal];
      } catch (error: any) {
        tumorElement.current!.innerHTML = `<div class="igv-error">${error.message}</div>`;
        normalElement.current!.innerHTML = "";
      }
    }
    load(); return () => { canceled = true; };
  }, [variants, artifacts, selected]);
  return <>
    <div className="page-heading"><div><Link className="back-link" to={`/projects/${id}`}><i className="fas fa-arrow-left" /> 返回项目</Link><h2>Tumor / Normal 证据审核</h2>
      <p>两个 IGV 窗口始终定位到同一正式报告突变。</p></div></div>
    <section className="portal-panel"><div className="panel-head"><div><h2>选择突变</h2><p>只列出最终报告位点</p></div>
      <select value={selected} onChange={(e) => setSelected(Number(e.target.value))}>{variants.map((v, index) =>
        <option value={index} key={v.id}>{v.gene} · {v.chrom}:{v.pos} · {v.ref}&gt;{v.alt}</option>)}</select></div></section>
    <div className="igv-dual-grid"><section className="portal-panel"><div className="igv-title tumor">肿瘤样本 · {variants[selected]?.tumor_sample}</div><div ref={tumorElement} className="igv-host" /></section>
      <section className="portal-panel"><div className="igv-title normal">正常样本 · {variants[selected]?.normal_sample}</div><div ref={normalElement} className="igv-host" /></section></div>
  </>;
}
