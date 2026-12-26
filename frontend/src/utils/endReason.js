/** Lý do kết thúc lượt để hiện ra màn: "Khách bận — hẹn gọi lại thứ 6". */
export const endText = (a) => [a.end_reason_name, a.cancel_note].filter(Boolean).join(' — ')
