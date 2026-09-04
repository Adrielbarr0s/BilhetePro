export type PerfilRisco = 'conservador' | 'moderado' | 'agressivo';
export type StatusBilhete = 'PENDENTE' | 'GREEN' | 'RED';

export interface Jogo {
  id?: number;
  bilhete_id?: number;
  time_casa: string;
  time_fora: string;
  mercado: string;
  odd: number;
  probabilidade: number;
  categoria?: string;
}

export interface Bilhete {
  id: number;
  username: string;
  perfil: PerfilRisco;
  valor_apostado: number;
  odd_total: number;
  retorno_potencial: number;
  status: StatusBilhete;
  created_at?: string;
  jogos: Jogo[];
}

export interface DashboardStats {
  saldo_atual: number;
  roi_percentage: number;
  taxa_acerto: number;
  bilhetes_green: number;
  bilhetes_red: number;
  banca_inicial: number;
}
