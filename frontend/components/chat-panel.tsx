"use client";

import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import ReactMarkdown from "react-markdown";
import {
  ArrowUp,
  CheckCircle2,
  FileAudio,
  FileText,
  Loader2,
  NotebookPen,
  PanelRightClose,
  Paperclip,
  Sparkles,
  Wrench,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  api,
  streamCoach,
  streamNudge,
  type ChatAttachment,
  type ChatMessage,
  type Task,
} from "@/lib/api";
import { cn } from "@/lib/utils";

const CHECKIN_PREFIX = "✓ Just completed: ";

const STARTERS = [
  "What should I focus on today?",
  "I missed two days this week — help me adjust",
  "Make this week a bit easier",
  "Quiz me on what I've learned so far",
];

interface LiveMessage {
  role: "user" | "assistant";
  content: string;
  changes: string[];
  attachment?: ChatAttachment | null;
}

export interface ChatPanelHandle {
  checkIn: (task: Task) => void;
}

export const ChatPanel = forwardRef<
  ChatPanelHandle,
  {
    planId: number;
    mobileOpen: boolean;
    onMobileClose: () => void;
    desktopOpen: boolean;
    onDesktopCollapse: () => void;
    onPlanChanged: () => void;
  }
>(function ChatPanel(
  {
    planId,
    mobileOpen,
    onMobileClose,
    desktopOpen,
    onDesktopCollapse,
    onPlanChanged,
  },
  ref
) {
  const [messages, setMessages] = useState<LiveMessage[]>([]);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [draft, setDraft] = useState<LiveMessage | null>(null);
  const [notesOpen, setNotesOpen] = useState(false);
  const [notes, setNotes] = useState<string | null>(null);

  const scrollRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const draftRef = useRef<LiveMessage | null>(null);
  const streamingRef = useRef(false);
  const queueRef = useRef<string[]>([]);
  const nudgedRef = useRef(false);

  useEffect(() => {
    api
      .chatHistory(planId)
      .then((rows: ChatMessage[]) =>
        setMessages(
          rows.map((r) => ({
            role: r.role,
            content: r.content,
            changes: r.changes,
            attachment: r.attachment,
          }))
        )
      )
      .catch(() => undefined)
      .finally(() => setHistoryLoaded(true));
  }, [planId]);

  const scrollToBottom = useCallback(() => {
    requestAnimationFrame(() => {
      scrollRef.current?.scrollTo({
        top: scrollRef.current.scrollHeight,
        behavior: "smooth",
      });
    });
  }, []);

  useEffect(scrollToBottom, [messages, draft, scrollToBottom]);

  const runStream = useCallback(
    async (
      start: (onEvent: Parameters<typeof streamCoach>[2]) => Promise<void>
    ) => {
      setStreaming(true);
      streamingRef.current = true;
      const live: LiveMessage = { role: "assistant", content: "", changes: [] };
      draftRef.current = live;
      setDraft({ ...live });
      let planTouched = false;
      try {
        await start((event) => {
          const current = draftRef.current;
          if (!current) return;
          if (event.type === "delta") {
            current.content += event.content;
            setDraft({ ...current });
          } else if (event.type === "tool") {
            current.changes = [...current.changes, event.summary];
            planTouched = true;
            setDraft({ ...current });
            onPlanChanged();
          } else if (event.type === "error") {
            toast.error(event.message);
          }
        });
        const finalMsg = draftRef.current;
        if (finalMsg && (finalMsg.content.trim() || finalMsg.changes.length)) {
          if (!finalMsg.content.trim()) {
            finalMsg.content = "Done — I've updated your plan.";
          }
          setMessages((prev) => [...prev, finalMsg]);
        }
      } catch (err) {
        toast.error(
          err instanceof Error ? err.message : "The coach is unreachable."
        );
      } finally {
        draftRef.current = null;
        setDraft(null);
        setStreaming(false);
        streamingRef.current = false;
        if (planTouched) onPlanChanged();
        const queued = queueRef.current.shift();
        if (queued) sendRef.current?.(queued);
      }
    },
    [onPlanChanged]
  );

  const send = useCallback(
    async (text?: string, attachment?: ChatAttachment) => {
      const content = (text ?? "").trim();
      if ((!content && !attachment) || streamingRef.current) {
        if (content && streamingRef.current) queueRef.current.push(content);
        return;
      }
      setMessages((prev) => [
        ...prev,
        {
          role: "user",
          content: content || `Here's my proof — ${attachment?.name}`,
          changes: [],
          attachment,
        },
      ]);
      await runStream((onEvent) =>
        streamCoach(planId, content, onEvent, { attachment })
      );
    },
    [planId, runStream]
  );

  const sendRef = useRef<typeof send | null>(null);
  sendRef.current = send;

  // proactive greeting — the server decides whether one is due
  useEffect(() => {
    if (!historyLoaded || nudgedRef.current) return;
    nudgedRef.current = true;
    runStream((onEvent) => streamNudge(planId, onEvent));
  }, [historyLoaded, planId, runStream]);

  useImperativeHandle(
    ref,
    () => ({
      checkIn(task: Task) {
        const msg = `${CHECKIN_PREFIX}“${task.title}”`;
        if (streamingRef.current) {
          queueRef.current.push(msg);
        } else {
          send(msg);
        }
      },
    }),
    [send]
  );

  function submitInput() {
    if (!input.trim()) return;
    const text = input;
    setInput("");
    send(text);
  }

  async function pickFile(file: File) {
    setUploading(true);
    try {
      const att = await api.uploadAttachment(planId, file);
      const text = input.trim();
      setInput("");
      await send(text, att);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function openNotes() {
    setNotesOpen(true);
    if (notes === null) {
      try {
        const { content } = await api.getProfile();
        setNotes(content);
      } catch {
        setNotes("");
      }
    }
  }

  return (
    <>
      <aside
        className={cn(
          "fixed inset-y-0 right-0 z-40 flex w-full max-w-[26rem] flex-col border-l border-border bg-paper shadow-[-12px_0_40px_rgba(60,50,30,0.08)] transition-transform duration-300 ease-out sm:w-[26rem]",
          // below lg the panel slides over and is driven by mobileOpen; from lg
          // up it docks beside the plan and is driven by desktopOpen (collapsible)
          mobileOpen ? "translate-x-0" : "translate-x-full",
          desktopOpen ? "lg:translate-x-0" : "lg:translate-x-full"
        )}
      >
        <header className="flex items-center justify-between border-b border-border bg-card/60 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex size-8 items-center justify-center rounded-full bg-flame font-display text-lg italic text-primary-foreground">
              *
            </span>
            <div>
              <p className="font-display text-[15px] font-semibold leading-none text-ink">
                Your coach
              </p>
              <p className="mt-1 font-mono text-[10px] uppercase tracking-widest text-moss">
                ● knows your plan
              </p>
            </div>
          </div>
          <div className="flex items-center gap-0.5">
            <Button
              variant="ghost"
              size="icon"
              onClick={openNotes}
              aria-label="Coach's notes about you"
              title="Coach's notes about you"
              className="text-ink-soft"
            >
              <NotebookPen className="size-4" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              onClick={onDesktopCollapse}
              aria-label="Hide coach"
              title="Hide coach"
              className="hidden text-ink-soft lg:inline-flex"
            >
              <PanelRightClose className="size-4" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              onClick={onMobileClose}
              aria-label="Close coach"
              className="text-ink-soft lg:hidden"
            >
              <X className="size-4" />
            </Button>
          </div>
        </header>

        <div ref={scrollRef} className="flex-1 overflow-y-auto px-5 py-5">
          {messages.length === 0 && !draft && historyLoaded && (
            <div className="flex h-full flex-col justify-center">
              <Sparkles className="size-5 text-flame" />
              <p className="font-display mt-3 text-xl font-medium leading-snug text-ink">
                I&rsquo;m here through the whole journey.
              </p>
              <p className="mt-2 text-[13.5px] leading-relaxed text-ink-soft">
                Ask me anything about your plan — or tell me what&rsquo;s
                changed, and I&rsquo;ll reshape the schedule around you.
              </p>
              <div className="mt-5 flex flex-col gap-2">
                {STARTERS.map((s) => (
                  <button
                    key={s}
                    onClick={() => send(s)}
                    className="rounded-xl border border-border bg-card px-3.5 py-2.5 text-left text-[13px] text-ink transition-colors hover:border-flame/50 hover:bg-flame-soft/40"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-col gap-4">
            {messages.map((m, i) => (
              <MessageBubble key={i} message={m} />
            ))}
            {draft && (
              <div>
                {draft.content === "" && draft.changes.length === 0 ? (
                  <div className="flex items-center gap-1.5 px-1 py-2">
                    <span className="typing-dot size-1.5 rounded-full bg-ink-soft" />
                    <span className="typing-dot size-1.5 rounded-full bg-ink-soft" />
                    <span className="typing-dot size-1.5 rounded-full bg-ink-soft" />
                  </div>
                ) : (
                  <MessageBubble message={draft} />
                )}
              </div>
            )}
          </div>
        </div>

        <div className="border-t border-border bg-card/60 p-4">
          <div className="flex items-end gap-1.5 rounded-2xl border border-border bg-card p-2 pl-2 focus-within:border-flame/50">
            <input
              ref={fileRef}
              type="file"
              accept="image/*,audio/*,video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) pickFile(f);
              }}
            />
            <Button
              variant="ghost"
              size="icon"
              onClick={() => fileRef.current?.click()}
              disabled={streaming || uploading}
              aria-label="Attach a photo or recording"
              title="Attach a photo or recording"
              className="size-9 shrink-0 rounded-full text-ink-soft"
            >
              {uploading ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Paperclip className="size-4" />
              )}
            </Button>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submitInput();
                }
              }}
              rows={Math.min(4, Math.max(1, input.split("\n").length))}
              placeholder="Talk to your coach…"
              className="max-h-32 flex-1 resize-none bg-transparent py-1.5 text-[14px] text-ink outline-none placeholder:text-ink-soft/60"
              disabled={streaming}
            />
            <Button
              size="icon"
              onClick={submitInput}
              disabled={streaming || !input.trim()}
              aria-label="Send"
              className="size-9 shrink-0 rounded-full"
            >
              <ArrowUp className="size-4" />
            </Button>
          </div>
        </div>
      </aside>

      <Dialog open={notesOpen} onOpenChange={setNotesOpen}>
        <DialogContent className="rounded-2xl bg-card sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="font-display flex items-center gap-2 text-xl">
              <NotebookPen className="size-4 text-flame" />
              Coach&rsquo;s notes about you
            </DialogTitle>
          </DialogHeader>
          <div className="coach-prose max-h-[60vh] overflow-y-auto text-[14px] leading-relaxed text-ink">
            {notes === null ? (
              <p className="text-ink-soft">Loading…</p>
            ) : notes === "" ? (
              <p className="text-ink-soft">
                Nothing yet — your coach takes notes as you talk and check
                things off, and uses them to personalize every plan.
              </p>
            ) : (
              <ReactMarkdown>{notes}</ReactMarkdown>
            )}
          </div>
          <p className="font-mono text-[10px] uppercase tracking-widest text-ink-soft">
            updates automatically after every conversation
          </p>
        </DialogContent>
      </Dialog>
    </>
  );
});

function MessageBubble({ message }: { message: LiveMessage }) {
  if (message.role === "user") {
    const checkin = message.content.startsWith(CHECKIN_PREFIX);
    if (checkin) {
      return (
        <div className="flex justify-end">
          <span className="inline-flex max-w-[85%] items-center gap-1.5 rounded-full border border-moss/40 bg-moss-soft px-3.5 py-1.5 text-[12.5px] font-medium text-moss">
            <CheckCircle2 className="size-3.5 shrink-0" />
            {message.content.slice(CHECKIN_PREFIX.length).replace(/[“”]/g, "")}
          </span>
        </div>
      );
    }
    return (
      <div className="flex flex-col items-end gap-1.5">
        {message.attachment && <AttachmentView att={message.attachment} />}
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-[14px] leading-relaxed text-paper">
          {message.content}
        </div>
      </div>
    );
  }
  return (
    <div className="max-w-full">
      {message.changes.length > 0 && (
        <div className="mb-2 flex flex-col gap-1.5">
          {message.changes.map((c, i) => (
            <span
              key={i}
              className="inline-flex w-fit items-center gap-1.5 rounded-full border border-moss/40 bg-moss-soft px-3 py-1 text-[12px] font-medium text-moss"
            >
              <Wrench className="size-3" />
              {c}
            </span>
          ))}
        </div>
      )}
      {message.content && (
        <div className="coach-prose text-[14px] leading-relaxed text-ink">
          <ReactMarkdown>{message.content}</ReactMarkdown>
        </div>
      )}
    </div>
  );
}

function AttachmentView({ att }: { att: ChatAttachment }) {
  const url = api.attachmentUrl(att);
  if (att.kind === "image") {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={url}
        alt={att.name}
        className="max-h-52 max-w-[85%] rounded-xl border border-border object-cover"
      />
    );
  }
  if (att.kind === "audio") {
    return <audio controls src={url} className="max-w-[85%]" />;
  }
  if (att.kind === "video") {
    return (
      <video controls src={url} className="max-h-52 max-w-[85%] rounded-xl" />
    );
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 text-[12.5px] text-ink-soft hover:text-flame"
    >
      {att.kind === "file" ? (
        <FileText className="size-3.5" />
      ) : (
        <FileAudio className="size-3.5" />
      )}
      {att.name}
    </a>
  );
}
