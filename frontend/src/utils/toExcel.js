/** Tải bảng ra file mở được bằng Excel, số để nguyên không có dấu chấm. */
export function toExcel(name, head, rows) {
  const line = r => r.map(v => `"${String(v ?? '').replace(/^[=+@]/, "'$&").replace(/"/g, '""')}"`).join(',')
  const url = URL.createObjectURL(new Blob(['\ufeff' + [head, ...rows].map(line).join('\r\n')], { type: 'text/csv;charset=utf-8' })), a = document.createElement('a')
  a.href = url; a.download = `${name}.csv`; a.click(); URL.revokeObjectURL(url)
}
