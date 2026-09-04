import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../environments/environment';
import { Bilhete, DashboardStats, PerfilRisco } from '../models/bilhete.model';

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  private readonly baseUrl = `${environment.apiUrl}/bilhetes`;

  constructor(private http: HttpClient) { }

  getBilhetes(username: string): Observable<Bilhete[]> {
    const params = new HttpParams().set('username', username);
    return this.http.get<Bilhete[]>(this.baseUrl, { params });
  }

  gerarBilhete(valor_apostado: number, qtd_jogos: number, perfil: PerfilRisco, username: string): Observable<{ bilhetes: Bilhete[] }> {
    return this.http.post<{ bilhetes: Bilhete[] }>(`${this.baseUrl}/gerar`, {
      valor_apostado,
      qtd_jogos,
      perfil,
      username
    });
  }

  atualizarStatus(id: number, status: string, username: string): Observable<{ success: boolean; id: number; status: string }> {
    return this.http.patch<{ success: boolean; id: number; status: string }>(
      `${this.baseUrl}/${id}/status`,
      { status, username }
    );
  }

  getDashboardStats(username: string, banca_inicial?: number): Observable<DashboardStats> {
    let params = new HttpParams().set('username', username);
    if (banca_inicial !== undefined && banca_inicial !== null) {
      params = params.set('banca_inicial', banca_inicial.toString());
    }
    return this.http.get<DashboardStats>(`${this.baseUrl}/dashboard/stats`, { params });
  }

  definirBanca(username: string, banca_inicial: number): Observable<{ success: boolean; username: string; banca_inicial: number }> {
    return this.http.post<{ success: boolean; username: string; banca_inicial: number }>(
      `${this.baseUrl}/dashboard/banca`,
      { username, banca_inicial }
    );
  }

  deletarBilhete(id: number, username: string): Observable<{ success: boolean; id: number }> {
    const params = new HttpParams().set('username', username);
    return this.http.delete<{ success: boolean; id: number }>(`${this.baseUrl}/${id}`, { params });
  }

  zerarHistorico(username: string): Observable<{ success: boolean; message: string }> {
    const params = new HttpParams().set('username', username);
    return this.http.delete<{ success: boolean; message: string }>(`${this.baseUrl}/zerar-tudo`, { params });
  }

  checarResultados(username: string): Observable<{ success: boolean; atualizados: number; bilhetes: any[]; placares_encontrados: number }> {
    return this.http.post<{ success: boolean; atualizados: number; bilhetes: any[]; placares_encontrados: number }>(
      `${this.baseUrl}/checar-resultados`,
      { username }
    );
  }
}
