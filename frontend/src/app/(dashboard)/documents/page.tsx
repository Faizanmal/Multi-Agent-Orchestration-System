"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import { Button } from "@/components/ui/button";
import apiClient from "@/lib/api";

type Evidence = { artifact_sha256: string; text_range: { start: number; end: number }; snippet: string };
type Field = { value: unknown; state: string; confidence: string; provenance: Evidence | Evidence[] | null };
type DocumentCase = {
  id: string; status: string; revision: number; source: { filename: string; sha256: string; bytes: number };
  fields: Record<string, Field>; issues: string[]; safety: { suspicious?: boolean; reasons?: string[] };
  source_text?: string; corrections: Array<{field:string;before:unknown;after:unknown}>;
  events: Array<{sequence:number;type:string;created_at:string}>;
  exports: Array<{mode:string;status:string;payload_sha256:string;receipt:Record<string,unknown>;data:Record<string,unknown>;verification:{payload_digest_matches:boolean;receipt_digest_matches:boolean}}>
  measurement?: {time_to_first_value_ms?:number;processing_cost?:{classification:string;value:number;unit:string};infrastructure_cost?:{classification:string;value:number|null}};
};
type Template = { title: string; description: string; steps: Array<{id:string;type:string;connector_write?:boolean;required?:boolean}> };
const displayField: Record<string,string> = { vendor:"Vendor", invoice_number:"Invoice number", invoice_date:"Invoice date", total:"Invoice total", line_items:"Line items" };
const newKey = () => typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
const diffValue = (value:unknown) => typeof value === "string" ? value : JSON.stringify(value ?? "unknown");

function HighlightedSource({ text, range }: { text:string; range?:{start:number;end:number} }) {
  if (!range || range.start < 0 || range.end > text.length || range.end <= range.start) return <pre className="max-h-[28rem] overflow-auto whitespace-pre-wrap rounded bg-muted p-3 text-sm">{text || "No text extracted."}</pre>;
  return <pre className="max-h-[28rem] overflow-auto whitespace-pre-wrap rounded bg-muted p-3 text-sm">{text.slice(0,range.start)}<mark className="rounded bg-amber-300 px-0.5 text-black">{text.slice(range.start,range.end)}</mark>{text.slice(range.end)}</pre>;
}

export default function DocumentWorkflowPage() {
  const [template,setTemplate]=useState<Template|null>(null);
  const [cases,setCases]=useState<Array<{id:string;filename:string;status:string;created_at:string}>>([]);
  const [active,setActive]=useState<DocumentCase|null>(null);
  const [selectedFile,setSelectedFile]=useState<File|null>(null);
  const [dirty,setDirty]=useState<Record<string,string>>({});
  const [selectedField,setSelectedField]=useState("vendor");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const activeField=active?.fields[selectedField];
  const selectedRange=useMemo(()=>{
    const provenance=activeField?.provenance;
    const item=Array.isArray(provenance)?provenance[0]:provenance;
    return item?.text_range;
  },[activeField]);

  const refreshCases=useCallback(async()=>{
    try { const response=await apiClient.getDocumentCases();const data=response.data as {template:Template;cases:Array<{id:string;filename:string;status:string;created_at:string}>};setTemplate(data.template);setCases(data.cases||[]); }
    catch { setError("Could not load document cases. Check workspace access and encrypted storage configuration."); }
  },[]);
  const loadCase=useCallback(async(id:string)=>{
    try { const response=await apiClient.getDocumentCase(id);setActive(response.data as DocumentCase);setDirty({});setError(""); }
    catch { setError("Document not found or unavailable in this workspace."); }
  },[]);
  useEffect(()=>{void refreshCases();},[refreshCases]);

  const submitIntake=async(sample:boolean)=>{
    if(!sample&&!selectedFile){setError("Choose a PDF, DOCX, TXT, PNG, or JPEG file first.");return;}
    setBusy(true);setError("");
    try { const form=new FormData();if(sample)form.append("sample","true");else if(selectedFile)form.append("file",selectedFile);
      const response=await apiClient.createDocumentCase(form,newKey());const data=response.data as DocumentCase;setActive(data);setDirty({});await refreshCases();
    } catch {setError("Intake failed. Check the file limit, encrypted storage key, and workspace permissions.");}
    finally {setBusy(false);}
  };
  const review=async(action:"approve"|"reject")=>{
    if(!active)return;setBusy(true);setError("");
    const corrections:Record<string,unknown>={};for(const [key,value] of Object.entries(dirty)){try{corrections[key]=key==="line_items"?JSON.parse(value):value;}catch{setError("Line items must be valid JSON before review.");setBusy(false);return;}}
    try { const response=await apiClient.reviewDocumentCase(active.id,action==="approve"?{action,corrections}:{action,reason:"Rejected by reviewer"});setActive(response.data as DocumentCase);setDirty({});await refreshCases(); }
    catch {setError("Review could not be saved. Reload the case before trying again.");}
    finally {setBusy(false);}
  };
  const retry=async()=>{if(!active)return;setBusy(true);try{const response=await apiClient.retryDocumentCase(active.id,newKey());setActive(response.data as DocumentCase);await refreshCases();}catch{setError("Retry failed. The encrypted source remains available for another attempt.");}finally{setBusy(false);}};
  const exportMock=async()=>{if(!active)return;setBusy(true);try{await apiClient.exportDocumentCase(active.id,newKey());setError("");setActive(await apiClient.getDocumentCase(active.id).then(r=>r.data as DocumentCase));}catch{setError("Mock export requires an approved review and an idempotency key.");}finally{setBusy(false);}};

  return <AppLayout><main className="mx-auto max-w-7xl space-y-6 p-4 md:p-8">
    <header><p className="text-sm font-medium text-primary">Publishable workflow · invoice.v1</p><h1 className="mt-1 text-3xl font-semibold">Document intake and review</h1><p className="mt-2 max-w-3xl text-muted-foreground">Upload a document or use the synthetic invoice. Validation, OCR and extraction run locally; no document text is sent to an AI provider. Export creates a read-only mock receipt.</p></header>
    <section className="rounded-xl border p-4"><h2 className="font-semibold">Workflow template: {template?.title||"Review and export an invoice"}</h2><p className="mt-1 text-sm text-muted-foreground">{template?.description}</p><ol className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">{template?.steps.map((step,index)=><li key={step.id} className="rounded-lg bg-muted/50 p-3 text-sm"><span className="mr-2 font-mono text-xs text-muted-foreground">{String(index+1).padStart(2,"0")}</span>{step.type.replaceAll("_"," ")}{step.connector_write===false&&<span className="ml-2 text-xs text-green-700">no connector write</span>}</li>)}</ol></section>
    {error&&<p role="alert" className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    <section className="grid gap-4 lg:grid-cols-[minmax(15rem,0.8fr)_minmax(0,2fr)]">
      <aside className="space-y-4 rounded-xl border p-4"><h2 className="font-semibold">1. Upload and validate</h2><input aria-label="Upload document" type="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" onChange={event=>setSelectedFile(event.target.files?.[0]||null)} className="block w-full text-sm"/><p className="text-xs text-muted-foreground">PDF, DOCX, TXT, PNG or JPEG · up to 20 MiB and 200 PDF pages.</p><div className="flex flex-wrap gap-2"><Button disabled={busy||!selectedFile} onClick={()=>void submitIntake(false)}>{busy?"Processing…":"Run document workflow"}</Button><Button disabled={busy} variant="outline" onClick={()=>void submitIntake(true)}>Use sample invoice</Button></div><h3 className="pt-3 font-medium">Recent cases</h3><ul className="space-y-1">{cases.map(item=><li key={item.id}><button className={`w-full rounded px-2 py-2 text-left text-sm hover:bg-muted ${active?.id===item.id?"bg-muted":""}`} onClick={()=>void loadCase(item.id)}><span className="block truncate font-medium">{item.filename}</span><span className="text-xs text-muted-foreground">{item.status} · {new Date(item.created_at).toLocaleString()}</span></button></li>)}{!cases.length&&<li className="text-sm text-muted-foreground">No documents yet.</li>}</ul></aside>
      <div className="space-y-4">
        {!active?<section className="flex min-h-64 items-center justify-center rounded-xl border border-dashed p-8 text-center text-muted-foreground">Upload a document to see validation, extraction, review, and export evidence.</section>:<>
          <section className="rounded-xl border p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-xl font-semibold">{active.source.filename}</h2><p className="mt-1 break-all font-mono text-xs text-muted-foreground">SHA-256 {active.source.sha256}</p><p className="mt-1 text-sm">{active.status.replaceAll("_"," ")} · revision {active.revision} · {active.source.bytes.toLocaleString()} bytes</p></div><div className="flex gap-2">{["unreadable","partial_extraction"].includes(active.status)&&<Button variant="outline" disabled={busy} onClick={()=>void retry()}>Retry extraction</Button>}{active.status==="needs_review"||active.status==="partial_extraction"?<><Button variant="outline" disabled={busy} onClick={()=>void review("reject")}>Reject review</Button><Button disabled={busy} onClick={()=>void review("approve")}>Approve reviewed fields</Button></>:null}{active.status==="reviewed"&&<Button disabled={busy} onClick={()=>void exportMock()}>Create mock export receipt</Button>}</div></div>
            {!!active.issues.length&&<div className="mt-4 rounded bg-amber-50 p-3 text-sm text-amber-950"><strong>Extraction issues</strong><ul className="mt-1 list-disc pl-5">{active.issues.map(issue=><li key={issue}>{issue.replaceAll("_"," ")}</li>)}</ul></div>}
            {active.safety?.suspicious&&<p className="mt-3 rounded bg-red-50 p-3 text-sm text-red-800">This document contains instruction-like text. It is treated as untrusted content and cannot change workflow permissions or export recipients.</p>}
          </section>
          <section className="grid gap-4 xl:grid-cols-2">
            <div className="rounded-xl border p-4"><h2 className="font-semibold">2. Proposed invoice fields</h2><p className="mb-3 text-xs text-muted-foreground">Evidence labels describe source matching; they are not calibrated probabilities. Unknown means no value was found.</p><div className="space-y-3">{Object.entries(active.fields).map(([name,field])=><div key={name} className="rounded-lg border p-3"><button className="text-left font-medium underline-offset-2 hover:underline" onClick={()=>setSelectedField(name)}>{displayField[name]||name}</button><p className="mb-2 text-xs text-muted-foreground">{field.state} · {field.confidence}</p>{name==="line_items"?<textarea className="min-h-32 w-full rounded border bg-background px-3 py-2 font-mono text-xs" aria-label="Edit line items JSON" disabled={!(["needs_review","partial_extraction"].includes(active.status))} value={dirty[name]??JSON.stringify(field.value??[],null,2)} onFocus={()=>setSelectedField(name)} onChange={event=>setDirty(current=>({...current,[name]:event.target.value}))}/>:<input className="w-full rounded border bg-background px-3 py-2" aria-label={`Edit ${displayField[name]}`} disabled={!(["needs_review","partial_extraction"].includes(active.status))} value={dirty[name]??(typeof field.value==="string"?field.value:"")} placeholder="Unknown — enter a reviewed value" onFocus={()=>setSelectedField(name)} onChange={event=>setDirty(current=>({...current,[name]:event.target.value}))}/>}<div className="mt-2 flex flex-wrap gap-2">{field.provenance&&<span className="rounded bg-green-50 px-2 py-1 text-xs text-green-800">source evidence attached</span>}</div></div>)}</div></div>
            <div className="rounded-xl border p-4"><h2 className="font-semibold">3. Source viewer</h2><p className="mb-3 text-xs text-muted-foreground">Selecting a field highlights its verified text range. Original and derived content are encrypted at rest.</p><HighlightedSource text={active.source_text||""} range={selectedRange}/><h3 className="mt-4 font-medium">Approval diff</h3>{active.corrections.length?<ul className="mt-2 space-y-1 text-sm">{active.corrections.map((row,index)=><li key={`${row.field}-${index}`} className="rounded bg-muted p-2"><strong>{displayField[row.field]||row.field}:</strong> {diffValue(row.before)} → {diffValue(row.after)}</li>)}</ul>:<p className="mt-1 text-sm text-muted-foreground">No corrections have been recorded.</p>}</div>
          </section>
          <section className="grid gap-4 xl:grid-cols-2"><div className="rounded-xl border p-4"><h2 className="font-semibold">4. Run evidence</h2><ol className="mt-3 space-y-2">{active.events.map(event=><li key={event.sequence} className="flex justify-between gap-3 border-b pb-2 text-sm"><span><span className="mr-2 font-mono text-xs text-muted-foreground">#{event.sequence}</span>{event.type.replaceAll("_"," ")}</span><time className="shrink-0 text-xs text-muted-foreground">{new Date(event.created_at).toLocaleTimeString()}</time></li>)}</ol><p className="mt-3 text-xs text-muted-foreground">Extraction processing time: {active.measurement?.time_to_first_value_ms??"—"} ms (server measured). Provider charge: {active.measurement?.processing_cost?.value??"—"} USD, local-only path. Infrastructure cost: {active.measurement?.infrastructure_cost?.classification||"unknown"}.</p></div><div className="rounded-xl border p-4"><h2 className="font-semibold">5. Export receipt</h2>{active.exports.map((item,index)=><div key={index} className="mt-3 rounded bg-muted p-3"><p className="font-medium">{item.mode} · {item.status}</p><p className="mt-1 text-xs">Effect state: proposed. External write: false.</p><p className="mt-1 text-xs">Receipt verification: {item.verification?.payload_digest_matches&&item.verification?.receipt_digest_matches?"verified":"failed"}</p><p className="mt-1 break-all font-mono text-xs">Payload SHA-256 {item.payload_sha256}</p><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(item.receipt,null,2)}</pre><h3 className="mt-3 text-sm font-medium">Mock export data</h3><pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(item.data,null,2)}</pre></div>)}{!active.exports.length&&<p className="mt-2 text-sm text-muted-foreground">No export receipt. A reviewed extraction can create a mock receipt; production connector writes are disabled here.</p>}</div></section>
        </>}
      </div>
    </section>
  </main></AppLayout>;
}
