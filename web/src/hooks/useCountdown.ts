import { useMutation, useQuery } from '@tanstack/react-query';
import { countdownApi } from '../lib/countdownApi';

/** The one `/countdown` read: Today's block and the absorption below it
 * share this key, so they can never disagree about which rows moved. */
export function useCountdown() {
  return useQuery({ queryKey: ['countdown'], queryFn: countdownApi.get });
}

export function useCountdownSwitch(goalId: number) {
  return useMutation({ mutationFn: (on: boolean) => countdownApi.setSwitch(goalId, on) });
}
