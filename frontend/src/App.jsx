import { useEffect, useMemo, useState } from 'react';
import { NavLink, Navigate, Route, Routes } from 'react-router-dom';
import {
  Bar,
  BarChart,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from 'recharts';

const MCP_BASE_URL = 'http://localhost:8001';
const AGENT_BASE_URL = 'http://localhost:8000';
const PIE_COLORS = ['#0f766e', '#0369a1', '#f59e0b', '#dc2626', '#7c3aed', '#65a30d', '#ea580c'];

export default function App() {
  const [refreshToken, setRefreshToken] = useState(0);

  function triggerRefresh() {
    setRefreshToken((x) => x + 1);
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <div className="mx-auto flex max-w-7xl gap-6 p-4 md:p-6">
        <aside className="sticky top-4 h-fit w-64 rounded-2xl bg-slate-900 p-4 text-slate-100 shadow">
          <h1 className="text-xl font-bold">Expense AI</h1>
          <p className="mt-1 text-xs text-slate-300">FastMCP + Agent demo</p>
          <nav className="mt-6 space-y-2">
            <SideLink to="/dashboard" label="Dashboard" />
            <SideLink to="/expenses" label="Expenses" />
            <SideLink to="/chat" label="Chat" />
          </nav>
        </aside>

        <main className="flex-1">
          <Routes>
            <Route
              path="/dashboard"
              element={<DashboardPage refreshToken={refreshToken} />}
            />
            <Route
              path="/expenses"
              element={<ExpensesPage refreshToken={refreshToken} onChanged={triggerRefresh} />}
            />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function SideLink({ to, label }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `block rounded-lg px-3 py-2 text-sm font-medium ${
          isActive ? 'bg-teal-600 text-white' : 'bg-slate-800 text-slate-200 hover:bg-slate-700'
        }`
      }
    >
      {label}
    </NavLink>
  );
}

function DashboardPage({ refreshToken }) {
  const { expenses, summary } = useExpensesData(refreshToken);

  const monthlyData = useMemo(() => {
    const monthMap = new Map();
    for (const exp of expenses) {
      const key = (exp.date || '').slice(0, 7);
      if (!key) continue;
      monthMap.set(key, (monthMap.get(key) || 0) + Number(exp.amount || 0));
    }
    return [...monthMap.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([month, total]) => ({ month, total: Number(total.toFixed(2)) }));
  }, [expenses]);

  const categoryData = useMemo(() => {
    return Object.entries(summary.by_category || {}).map(([name, value]) => ({
      name,
      value: Number(value)
    }));
  }, [summary]);

  const avgExpense = summary.count ? summary.total / summary.count : 0;
  const topCategoryEntry = Object.entries(summary.by_category || {}).sort((a, b) => b[1] - a[1])[0];
  const topCategory = topCategoryEntry ? `${topCategoryEntry[0]} (${topCategoryEntry[1].toFixed(2)})` : 'N/A';

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Dashboard</h2>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard title="Total Spend" value={summary.total.toFixed(2)} />
        <SummaryCard title="Total Expenses" value={String(summary.count)} />
        <SummaryCard title="Average Expense" value={avgExpense.toFixed(2)} />
        <SummaryCard title="Top Category" value={topCategory} />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="rounded-2xl bg-white p-4 shadow xl:col-span-2">
          <h3 className="mb-4 text-lg font-semibold">Monthly Spending</h3>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthlyData}>
                <XAxis dataKey="month" />
                <YAxis />
                <Tooltip />
                <Bar dataKey="total" fill="#0f766e" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="rounded-2xl bg-white p-4 shadow">
          <h3 className="mb-4 text-lg font-semibold">Category Distribution</h3>
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={categoryData} dataKey="value" nameKey="name" outerRadius={100} label>
                  {categoryData.map((entry, index) => (
                    <Cell key={entry.name} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Legend />
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>
    </div>
  );
}

function SummaryCard({ title, value }) {
  return (
    <article className="rounded-2xl bg-white p-4 shadow">
      <p className="text-sm text-slate-500">{title}</p>
      <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
    </article>
  );
}

function ExpensesPage({ refreshToken, onChanged }) {
  const { expenses } = useExpensesData(refreshToken);
  const [form, setForm] = useState({
    amount: '',
    category: '',
    description: '',
    date: new Date().toISOString().slice(0, 10)
  });
  const [error, setError] = useState('');

  async function onSubmit(e) {
    e.preventDefault();
    setError('');

    const payload = {
      amount: Number(form.amount),
      category: form.category.trim(),
      description: form.description.trim(),
      date: form.date
    };

    if (!payload.amount || !payload.category || !payload.description || !payload.date) {
      setError('All fields are required.');
      return;
    }

    const res = await fetch(`${MCP_BASE_URL}/expenses`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    if (!res.ok) {
      setError('Failed to add expense.');
      return;
    }

    setForm({
      amount: '',
      category: '',
      description: '',
      date: new Date().toISOString().slice(0, 10)
    });
    onChanged();
  }

  async function onDelete(id) {
    const res = await fetch(`${MCP_BASE_URL}/expenses/${id}`, { method: 'DELETE' });
    if (res.ok) {
      onChanged();
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Expenses</h2>

      <section className="rounded-2xl bg-white p-4 shadow">
        <h3 className="text-lg font-semibold">Add Expense</h3>
        <form className="mt-4 grid gap-3 md:grid-cols-4" onSubmit={onSubmit}>
          <input
            className="rounded-lg border p-2"
            type="number"
            step="0.01"
            placeholder="Amount"
            value={form.amount}
            onChange={(e) => setForm((f) => ({ ...f, amount: e.target.value }))}
            required
          />
          <input
            className="rounded-lg border p-2"
            placeholder="Category"
            value={form.category}
            onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
            required
          />
          <input
            className="rounded-lg border p-2"
            placeholder="Description"
            value={form.description}
            onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
            required
          />
          <input
            className="rounded-lg border p-2"
            type="date"
            value={form.date}
            onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))}
            required
          />
          <button className="rounded-lg bg-teal-700 px-4 py-2 font-semibold text-white md:col-span-4" type="submit">
            Add Expense
          </button>
        </form>
        {error ? <p className="mt-3 text-sm text-red-600">{error}</p> : null}
      </section>

      <section className="rounded-2xl bg-white p-4 shadow">
        <h3 className="mb-4 text-lg font-semibold">Expense Table</h3>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-slate-100 text-slate-600">
              <tr>
                <th className="px-3 py-2">ID</th>
                <th className="px-3 py-2">Date</th>
                <th className="px-3 py-2">Category</th>
                <th className="px-3 py-2">Description</th>
                <th className="px-3 py-2">Amount</th>
                <th className="px-3 py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {expenses.map((exp) => (
                <tr key={exp.id} className="border-b">
                  <td className="px-3 py-2">{exp.id}</td>
                  <td className="px-3 py-2">{exp.date}</td>
                  <td className="px-3 py-2 capitalize">{exp.category}</td>
                  <td className="px-3 py-2">{exp.description}</td>
                  <td className="px-3 py-2">{Number(exp.amount).toFixed(2)}</td>
                  <td className="px-3 py-2">
                    <button
                      className="rounded bg-red-600 px-3 py-1 text-xs font-semibold text-white"
                      onClick={() => onDelete(exp.id)}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function ChatPage() {
  const [messages, setMessages] = useState([
    { role: 'assistant', text: 'Hi. Ask me to log or analyze your spending.' }
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);

  async function sendMessage(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;

    const nextMessages = [...messages, { role: 'user', text }];
    setMessages(nextMessages);
    setInput('');
    setSending(true);

    const history = nextMessages
      .slice(0, -1)
      .map((m) => ({ role: m.role, content: m.text }));

    try {
      const res = await fetch(`${AGENT_BASE_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, history })
      });
      const data = await res.json();
      setMessages((m) => [...m, { role: 'assistant', text: data.reply || data.detail || 'No response' }]);
    } catch {
      setMessages((m) => [...m, { role: 'assistant', text: 'Agent request failed.' }]);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-bold">Chat</h2>
      <section className="rounded-2xl bg-white p-4 shadow">
        <div className="h-[460px] overflow-y-auto rounded-xl border bg-slate-50 p-4">
          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`mb-3 rounded-lg px-3 py-2 ${
                msg.role === 'user' ? 'bg-slate-900 text-white' : 'bg-white text-slate-800'
              }`}
            >
              <span className="text-xs font-semibold uppercase opacity-70">{msg.role}</span>
              <p className="mt-1 text-sm">{msg.text}</p>
            </div>
          ))}
        </div>

        <form className="mt-4 flex gap-2" onSubmit={sendMessage}>
          <input
            className="flex-1 rounded-lg border p-2"
            placeholder="Try: Add 450 for groceries and show summary"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button
            className="rounded-lg bg-blue-700 px-4 py-2 font-semibold text-white disabled:opacity-60"
            type="submit"
            disabled={sending}
          >
            {sending ? 'Sending...' : 'Send'}
          </button>
        </form>
      </section>
    </div>
  );
}

function useExpensesData(refreshToken) {
  const [expenses, setExpenses] = useState([]);
  const [summary, setSummary] = useState({ count: 0, total: 0, by_category: {} });

  useEffect(() => {
    async function load() {
      try {
        const [expensesRes, summaryRes] = await Promise.all([
          fetch(`${MCP_BASE_URL}/expenses`),
          fetch(`${MCP_BASE_URL}/summary`)
        ]);

        const expensesData = await expensesRes.json();
        const summaryData = await summaryRes.json();

        setExpenses(expensesData.expenses || []);
        setSummary({
          count: Number(summaryData.count || 0),
          total: Number(summaryData.total || 0),
          by_category: summaryData.by_category || {}
        });
      } catch {
        setExpenses([]);
        setSummary({ count: 0, total: 0, by_category: {} });
      }
    }

    load();
  }, [refreshToken]);

  return { expenses, summary };
}
