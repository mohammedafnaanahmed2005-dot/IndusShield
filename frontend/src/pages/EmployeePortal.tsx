import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Mail,
  Package,
  Paperclip,
  Send,
  Table2,
  Upload,
  Wrench,
} from "lucide-react";
import { api } from "../services/api";
import { playValidChime } from "../utils/alertSound";

type Tab = "tasks" | "mail" | "files" | "sheet" | "inventory" | "maintenance" | "documents";

const INITIAL_INBOX = [
  { id: "m1", from: "Operations HQ <ops@industrial-mfg.local>", subject: "Daily Shift Inspection Reminder", body: "Please verify Line A & B metrics and upload the signed Excel sheet before 6 PM.", read: false },
  { id: "m2", from: "IT Security <security@industrial-mfg.local>", subject: "Adaptive Auth Verification Confirmed", body: "Your face & iris biometric verification passed successfully.", read: false },
  { id: "m3", from: "Plant Manager <pm@industrial-mfg.local>", subject: "Weekly QA Presentation Needed", body: "Attach the updated PPT summary under Documents / Attachments.", read: true },
];

export const EmployeePortal: React.FC = () => {
  const [tab, setTab] = useState<Tab>("tasks");
  const [tasks, setTasks] = useState<Array<{ id: string; title: string; category: string; priority: string; status: string }>>([]);
  const [inventory, setInventory] = useState<Array<{ id: string; sku: string; name: string; quantity: number; unit: string; reorder_level: number; location_bay: string; status: string }>>([]);
  const [maintenance, setMaintenance] = useState<Array<{ id: string; machine_code: string; machine_name: string; issue_summary: string; severity: string; status: string }>>([]);
  const [documents, setDocuments] = useState<Array<{ id: string; title: string; doc_type: string; department: string; file_name: string; content_preview: string }>>([]);
  const [msg, setMsg] = useState<string | null>(null);

  // Mail checking & sending
  const [inbox, setInbox] = useState(INITIAL_INBOX);
  const [mailForm, setMailForm] = useState({ recipient: "supervisor@industrial-mfg.local", subject: "", body: "" });

  // File attachment (PDF, Excel, Word, PPT)
  const [attachTitle, setAttachTitle] = useState("");
  const [attachFile, setAttachFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  // Interactive Spreadsheet ("Typing in Sheet")
  const [sheetTitle, setSheetTitle] = useState("Shift Production Sheet");
  const [sheetRows, setSheetRows] = useState<string[][]>([
    ["Machine ID", "Output Units", "Defects", "Operator Notes"],
    ["CNC-01", "140", "1", "Normal run"],
    ["PRS-02", "95", "0", "Checked pressure"],
    ["CON-07", "210", "2", "Calibrated sensor"],
  ]);

  const [ticket, setTicket] = useState({ machine_code: "", machine_name: "", issue_summary: "", severity: "medium" });

  const loadAll = async () => {
    const [t, i, m, d] = await Promise.all([
      api.get("/api/employee/tasks"),
      api.get("/api/employee/inventory"),
      api.get("/api/employee/maintenance"),
      api.get("/api/employee/documents"),
    ]);
    setTasks(t.data);
    setInventory(i.data);
    setMaintenance(m.data);
    setDocuments(d.data);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const completeTask = async (id: string) => {
    await api.post(`/api/employee/tasks/${id}/complete`, {});
    playValidChime();
    setMsg("Task marked completed and recorded in audit trail.");
    loadAll();
  };

  const handleSendMail = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post("/api/employee/mail/send", mailForm);
    playValidChime();
    setMsg(`Mail sent to ${mailForm.recipient}.`);
    setMailForm({ ...mailForm, subject: "", body: "" });
    loadAll();
  };

  const handleUploadAttachment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!attachFile) return;
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", attachFile);
      formData.append("title", attachTitle || attachFile.name);
      formData.append("doc_type", "Attachment");
      const token = localStorage.getItem("access_token");
      const res = await fetch(`${api.defaults.baseURL}/api/employee/attachments`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json();
        setMsg(err.detail || "Upload failed.");
        return;
      }
      const data = await res.json();
      playValidChime();
      setMsg(`Attached "${data.file_name}" (${data.size_kb} KB) successfully.`);
      setAttachTitle("");
      setAttachFile(null);
      loadAll();
    } finally {
      setUploading(false);
    }
  };

  const handleSaveSheet = async () => {
    await api.post("/api/employee/sheet", { sheet_title: sheetTitle, rows: sheetRows });
    playValidChime();
    setMsg(`Spreadsheet "${sheetTitle}" saved (${sheetRows.length} rows).`);
    loadAll();
  };

  const updateCell = (r: number, c: number, val: string) => {
    setSheetRows((prev) => prev.map((row, ri) => (ri === r ? row.map((cell, ci) => (ci === c ? val : cell)) : row)));
  };

  const submitTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.post("/api/employee/maintenance", ticket);
    playValidChime();
    setTicket({ machine_code: "", machine_name: "", issue_summary: "", severity: "medium" });
    setMsg("Maintenance ticket created.");
    loadAll();
  };

  const tabs: Array<{ id: Tab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: "tasks", label: "My Tasks", icon: ClipboardCheck },
    { id: "mail", label: "Mail Checking", icon: Mail },
    { id: "files", label: "Send & Attach Files", icon: Paperclip },
    { id: "sheet", label: "Type in Sheet", icon: Table2 },
    { id: "inventory", label: "Inventory", icon: Package },
    { id: "maintenance", label: "Maintenance", icon: Wrench },
    { id: "documents", label: "Documents", icon: FileText },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {tabs.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-medium transition ${
                tab === t.id
                  ? "bg-blue-600 text-white"
                  : "bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300"
              }`}
            >
              <Icon className="w-3.5 h-3.5" /> {t.label}
            </button>
          );
        })}
      </div>

      {msg && (
        <div className="text-xs px-4 py-2.5 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300 border border-emerald-200">
          {msg}
        </div>
      )}

      {tab === "tasks" && (
        <div className="grid md:grid-cols-2 gap-4">
          {tasks.map((t) => (
            <div key={t.id} className="enterprise-card p-5 flex items-center justify-between gap-4">
              <div>
                <div className="font-semibold text-sm">{t.title}</div>
                <div className="text-xs text-slate-500 mt-1">{t.category} • Priority: {t.priority}</div>
              </div>
              {t.status === "completed" ? (
                <span className="inline-flex items-center gap-1 text-xs text-emerald-600 font-semibold">
                  <CheckCircle2 className="w-4 h-4" /> Done
                </span>
              ) : (
                <button onClick={() => completeTask(t.id)} className="btn-primary py-1.5 px-3 text-xs">
                  Complete
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "mail" && (
        <div className="grid lg:grid-cols-2 gap-5">
          <div className="enterprise-card p-5 space-y-3">
            <h3 className="font-semibold text-sm flex items-center gap-2">
              <Mail className="w-4 h-4 text-blue-600" /> Inbox (Check Mail)
            </h3>
            <div className="space-y-2.5">
              {inbox.map((m) => (
                <div
                  key={m.id}
                  onClick={() => setInbox((prev) => prev.map((x) => (x.id === m.id ? { ...x, read: true } : x)))}
                  className={`p-3 rounded-lg border cursor-pointer text-xs transition ${
                    m.read
                      ? "bg-slate-50 dark:bg-slate-800/40 border-slate-200 dark:border-slate-700"
                      : "bg-blue-50/70 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800"
                  }`}
                >
                  <div className="flex justify-between font-semibold">
                    <span>{m.subject}</span>
                    {!m.read && <span className="text-[10px] text-blue-600">NEW</span>}
                  </div>
                  <div className="text-[11px] text-slate-500">{m.from}</div>
                  <div className="mt-1 text-slate-600 dark:text-slate-300">{m.body}</div>
                </div>
              ))}
            </div>
          </div>

          <form onSubmit={handleSendMail} className="enterprise-card p-5 space-y-3">
            <h3 className="font-semibold text-sm flex items-center gap-2">
              <Send className="w-4 h-4 text-teal-600" /> Compose & Send Mail
            </h3>
            <input required placeholder="Recipient Email" value={mailForm.recipient} onChange={(e) => setMailForm({ ...mailForm, recipient: e.target.value })} className="input-field" />
            <input required placeholder="Subject" value={mailForm.subject} onChange={(e) => setMailForm({ ...mailForm, subject: e.target.value })} className="input-field" />
            <textarea required rows={4} placeholder="Write message..." value={mailForm.body} onChange={(e) => setMailForm({ ...mailForm, body: e.target.value })} className="input-field" />
            <button type="submit" className="btn-primary w-full"><Send className="w-4 h-4" /> Send Mail</button>
          </form>
        </div>
      )}

      {tab === "files" && (
        <form onSubmit={handleUploadAttachment} className="enterprise-card p-6 max-w-xl space-y-4">
          <h3 className="font-semibold text-sm flex items-center gap-2">
            <Upload className="w-4 h-4 text-blue-600" /> Attach PDF, Excel, Word, or PowerPoint File
          </h3>
          <input placeholder="Document Title (optional)" value={attachTitle} onChange={(e) => setAttachTitle(e.target.value)} className="input-field" />
          <label className="block border-2 border-dashed border-slate-300 dark:border-slate-700 rounded-xl p-6 text-center cursor-pointer hover:border-blue-500 transition">
            <Paperclip className="w-6 h-6 mx-auto text-slate-400 mb-2" />
            <div className="text-xs font-medium text-slate-700 dark:text-slate-200">
              {attachFile ? `Selected: ${attachFile.name}` : "Click to choose PDF, Excel (.xlsx/.xls), Word (.docx/.doc), or PPT (.pptx/.ppt)"}
            </div>
            <input
              type="file"
              accept=".pdf,.xlsx,.xls,.doc,.docx,.ppt,.pptx,.csv,.txt"
              className="hidden"
              onChange={(e) => setAttachFile(e.target.files?.[0] || null)}
            />
          </label>
          <button type="submit" disabled={!attachFile || uploading} className="btn-primary w-full">
            <Upload className="w-4 h-4" /> {uploading ? "Uploading..." : "Upload & Send File"}
          </button>
        </form>
      )}

      {tab === "sheet" && (
        <div className="enterprise-card p-5 space-y-4 overflow-x-auto">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <input value={sheetTitle} onChange={(e) => setSheetTitle(e.target.value)} className="input-field max-w-xs font-semibold" />
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setSheetRows((prev) => [...prev, ["", "", "", ""]])}
                className="btn-secondary text-xs"
              >
                + Add Row
              </button>
              <button type="button" onClick={handleSaveSheet} className="btn-primary text-xs">
                Save Sheet
              </button>
            </div>
          </div>
          <table className="w-full text-xs border border-slate-200 dark:border-slate-700">
            <tbody>
              {sheetRows.map((row, ri) => (
                <tr key={ri} className={ri === 0 ? "bg-slate-100 dark:bg-slate-800 font-semibold" : ""}>
                  {row.map((cell, ci) => (
                    <td key={ci} className="border border-slate-200 dark:border-slate-700 p-1">
                      <input
                        value={cell}
                        onChange={(e) => updateCell(ri, ci, e.target.value)}
                        className="w-full bg-transparent px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-500 rounded"
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "inventory" && (
        <div className="enterprise-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-slate-500 uppercase">
              <tr>
                <th className="text-left px-4 py-3">SKU</th>
                <th className="text-left px-4 py-3">Material</th>
                <th className="text-left px-4 py-3">Quantity</th>
                <th className="text-left px-4 py-3">Bay</th>
                <th className="text-left px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {inventory.map((i) => (
                <tr key={i.id}>
                  <td className="px-4 py-3 font-mono">{i.sku}</td>
                  <td className="px-4 py-3 font-medium">{i.name}</td>
                  <td className="px-4 py-3">{i.quantity} {i.unit}</td>
                  <td className="px-4 py-3">{i.location_bay}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full font-semibold ${
                      i.status === "low_stock" ? "bg-amber-100 text-amber-700" : "bg-emerald-100 text-emerald-700"
                    }`}>
                      {i.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "maintenance" && (
        <div className="grid lg:grid-cols-3 gap-5">
          <form onSubmit={submitTicket} className="enterprise-card p-5 space-y-3">
            <h3 className="font-semibold text-sm">Report Machine Issue</h3>
            <input required placeholder="Machine Code (e.g. CNC-04)" value={ticket.machine_code} onChange={(e) => setTicket({ ...ticket, machine_code: e.target.value })} className="input-field" />
            <input required placeholder="Machine Name" value={ticket.machine_name} onChange={(e) => setTicket({ ...ticket, machine_name: e.target.value })} className="input-field" />
            <input required placeholder="Issue Summary" value={ticket.issue_summary} onChange={(e) => setTicket({ ...ticket, issue_summary: e.target.value })} className="input-field" />
            <select value={ticket.severity} onChange={(e) => setTicket({ ...ticket, severity: e.target.value })} className="input-field">
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
            <button type="submit" className="btn-primary w-full">Submit Ticket</button>
          </form>
          <div className="lg:col-span-2 space-y-3">
            {maintenance.map((m) => (
              <div key={m.id} className="enterprise-card p-4 flex items-center justify-between">
                <div>
                  <div className="font-semibold text-sm">{m.machine_code} — {m.machine_name}</div>
                  <div className="text-xs text-slate-500 mt-0.5">{m.issue_summary}</div>
                </div>
                <span className="text-xs font-semibold uppercase px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800">{m.status}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "documents" && (
        <div className="grid md:grid-cols-2 gap-4">
          {documents.map((d) => (
            <div key={d.id} className="enterprise-card p-5 space-y-1.5">
              <div className="text-xs text-blue-600 font-semibold">{d.doc_type} • {d.department}</div>
              <div className="font-semibold text-sm">{d.title}</div>
              <div className="text-xs text-slate-500 whitespace-pre-line">{d.content_preview}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
