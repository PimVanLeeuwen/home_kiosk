import { createContext, useContext } from 'react'
import type { Incident } from './types'

/**
 * The hub's open incidents that need a look (warnings and errors, worst first) and the ones
 * dismissed until they resolve, fetched once by the layout for the dots on the spaces and tabs,
 * Today, House's overview and the NAS page.
 */
export const OpenIncidents = createContext<{ open: Incident[]; dismissed: Incident[]; loaded: boolean; reload: () => void }>({
  open: [],
  dismissed: [],
  loaded: false,
  reload: () => {},
})

export const useOpenIncidents = () => useContext(OpenIncidents)
