import { createContext, useContext } from 'react'

/** base: nick, bài, người, bác sĩ, chương trình, dịch vụ, quyền · stamp: tăng khi có thay đổi · refresh() · go(tab) */
export const SeedCtx = createContext(null)
export const useSeed = () => useContext(SeedCtx)
