import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { authKeys } from '../../api/queryKeys'
import { getSession, logout } from '../../api/authApi'

/**
 * A 401 here just means "not logged in" — not a transient failure worth
 * retrying (10-coding-standards.md SS15.9 loading/error/success states).
 */
export function useSession() {
  return useQuery({
    queryKey: authKeys.session,
    queryFn: getSession,
    retry: false,
  })
}

export function useLogout() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: logout,
    onSuccess: () => {
      queryClient.setQueryData(authKeys.session, undefined)
      queryClient.invalidateQueries({ queryKey: authKeys.session })
    },
  })
}
