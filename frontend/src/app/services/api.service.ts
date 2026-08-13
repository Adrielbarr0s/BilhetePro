import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  private apiUrl = 'http://localhost:8000/api/bilhetes';

  constructor(private http: HttpClient) { }

  getBilhetes(username: string): Observable<any[]> {
    return this.http.get<any[]>(`${this.apiUrl}/?username=${username}`);
  }

  gerarBilhete(valor_apostado: number, qtd_jogos: number, perfil: string, username: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/gerar`, { valor_apostado, qtd_jogos, perfil, username });
  }

  atualizarStatus(id: number, status: string): Observable<any> {
    return this.http.patch<any>(`${this.apiUrl}/${id}/status`, { status });
  }

  getDashboardStats(username: string, banca_inicial?: number): Observable<any> {
    let url = `${this.apiUrl}/dashboard/stats?username=${username}`;
    if (banca_inicial !== undefined) {
      url += `&banca_inicial=${banca_inicial}`;
    }
    return this.http.get<any>(url);
  }

  deletarBilhete(id: number): Observable<any> {
    return this.http.delete<any>(`${this.apiUrl}/${id}`);
  }

  zerarHistorico(username: string): Observable<any> {
    return this.http.delete<any>(`${this.apiUrl}/zerar-tudo?username=${username}`);
  }

  checarResultados(username: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/checar-resultados`, { username });
  }
}
