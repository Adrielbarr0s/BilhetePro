import { Component, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { finalize } from 'rxjs/operators';
import { ApiService } from './services/api.service';
import { BancaChartComponent } from './components/banca-chart.component';
import { Bilhete, DashboardStats, PerfilRisco } from './models/bilhete.model';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule, BancaChartComponent],
  templateUrl: './app.html'
})
export class AppComponent implements OnInit {
  
  // Gestão de Usuário
  currentUser: string = '';
  tempUsername: string = ''; // Para o header
  loginName: string = ''; // Para o modal obrigatório
  
  stats: DashboardStats = {
    saldo_atual: 0.0,
    roi_percentage: 0.0,
    taxa_acerto: 0.0,
    bilhetes_green: 0,
    bilhetes_red: 0,
    banca_inicial: 1000.0
  };

  bilhetes: Bilhete[] = [];

  // Configurações da Banca
  bancaInicial: number = 1000.0;
  valorApostaPadrao: number = 50.0;
  showModalBanca: boolean = false;
  showLoginModal: boolean = false;
  isGenerating: boolean = false;
  isChecandoPlacares: boolean = false;
  copySuccess: boolean = false;

  // Filtros Avançados
  perfilRisco: PerfilRisco = 'moderado';
  stakePercentage: number = 5; // Em %, valor custom padrão

  constructor(private apiService: ApiService, private cdr: ChangeDetectorRef) {}

  ngOnInit() {
    if(this.currentUser) {
      this.carregarDados();
    }
  }

  carregarDados() {
    if(!this.currentUser) return;
    
    this.apiService.getBilhetes(this.currentUser).subscribe({
      next: (res) => {
        this.bilhetes = res;
        this.cdr.detectChanges();
      },
      error: (err) => {
        console.error("Erro ao carregar bilhetes:", err);
      }
    });

    this.apiService.getDashboardStats(this.currentUser).subscribe({
      next: (res) => {
        this.stats = res;
        this.bancaInicial = res.banca_inicial;
        this.calcularValorSugerido(this.stakePercentage);
        this.cdr.detectChanges();
      },
      error: (err) => {
        console.error("Erro ao carregar dashboard stats:", err);
      }
    });
  }

  loginHeader() {
    if(this.tempUsername.trim().length > 0) {
      this.currentUser = this.tempUsername.trim();
      this.carregarDados();
    }
  }

  // Modals
  toggleModalBanca() {
    this.showModalBanca = !this.showModalBanca;
  }

  salvarBanca() {
    this.toggleModalBanca();
    if (this.currentUser) {
      this.apiService.definirBanca(this.currentUser, this.bancaInicial).subscribe({
        next: () => {
          this.carregarDados();
        },
        error: (err) => {
          console.error("Erro ao salvar banca:", err);
          alert(err.error?.detail || "Erro ao salvar o saldo da banca.");
        }
      });
    }
  }
  
  closeLoginModal() {
    this.showLoginModal = false;
  }

  registrarEGerar() {
    if(this.loginName.trim().length > 0) {
      this.currentUser = this.loginName.trim();
      this.tempUsername = this.currentUser;
      this.showLoginModal = false;
      this.executarGeracao();
    } else {
      alert("Por favor, digite um nome válido.");
    }
  }
  
  setPerfilRisco(perfil: PerfilRisco) {
    this.perfilRisco = perfil;
    this.cdr.detectChanges();
  }

  // Bilhete PENDENTE do perfil selecionado (Seguro/Mod./Agr.) no cupom
  get bilheteAtivo(): Bilhete | null {
    if (!this.bilhetes || this.bilhetes.length === 0) return null;
    const pendentes = this.bilhetes.filter(b => b.status === 'PENDENTE');
    if (pendentes.length === 0) return null;
    return pendentes.find(b => b.perfil === this.perfilRisco) || pendentes[0];
  }

  // Retorno Previsto recalculado EM TEMPO REAL no rodapé do cupom
  get retornoPrevisto(): number {
    return Math.round(this.valorApostaPadrao * (this.bilheteAtivo ? this.bilheteAtivo.odd_total : 1.0) * 100) / 100;
  }

  // Trajetória da banca para o gráfico
  get pontosBanca(): { rotulo: string; saldo: number }[] {
    if (!this.currentUser || !this.bilhetes) return [];
    const resolvidos = this.bilhetes
      .filter(b => b.status === 'GREEN' || b.status === 'RED')
      .sort((a, b) => a.id - b.id);

    const pontos: { rotulo: string; saldo: number }[] = [{ rotulo: 'Início', saldo: this.bancaInicial }];
    let saldo = this.bancaInicial;
    for (const b of resolvidos) {
      if (b.status === 'GREEN') {
        saldo += b.retorno_potencial - b.valor_apostado;
      } else {
        saldo -= b.valor_apostado;
      }
      pontos.push({ rotulo: `#${b.id}`, saldo: Math.round(saldo * 100) / 100 });
    }
    return pontos;
  }

  checarResultados() {
    if (this.isChecandoPlacares || !this.currentUser) return;
    this.isChecandoPlacares = true;
    this.cdr.detectChanges();

    this.apiService.checarResultados(this.currentUser).subscribe({
      next: (res) => {
        this.isChecandoPlacares = false;
        this.cdr.detectChanges();
        this.carregarDados();
        if (res.atualizados > 0) {
          alert(`Placares atualizados: ${res.atualizados} bilhete(s) resolvido(s) automaticamente (GREEN/RED).`);
        } else {
          alert('Nenhum bilhete pendente com placar final disponível ainda. Os jogos de hoje ainda estão em andamento.');
        }
      },
      error: (err) => {
        this.isChecandoPlacares = false;
        this.cdr.detectChanges();
        console.error("Erro ao checar placares:", err);
        alert(err.error?.detail || "Falha ao consultar os placares dos jogos.");
      }
    });
  }
  
  calcularValorSugerido(percentage: number) {
    this.stakePercentage = percentage;
    const saldoBase = this.stats.saldo_atual > 0 ? this.stats.saldo_atual : this.bancaInicial;
    this.valorApostaPadrao = parseFloat(((saldoBase * percentage) / 100).toFixed(2));
    this.cdr.detectChanges();
  }

  copiarParaWhatsApp() {
    const b = this.bilheteAtivo;
    if (!b) return;
    
    let texto = `🎟️ *BILHETEPRO - SUGESTÃO DO DIA* 🎟️\n`;
    texto += `👤 Apostador: ${this.currentUser}\n`;
    texto += `🔥 Perfil: ${(b.perfil || this.perfilRisco).toUpperCase()}\n`;
    texto += `💰 Aposta Sugerida: R$ ${this.valorApostaPadrao.toFixed(2)}\n`;
    texto += `📈 Odd Total Combinada: @${b.odd_total.toFixed(2)}\n\n`;
    
    b.jogos.forEach((j) => {
      texto += `⚽ *${j.time_casa} x ${j.time_fora}*\n`;
      texto += `🎯 Mercado: ${j.mercado}\n`;
      texto += `📊 Odd: @${j.odd.toFixed(2)} | Prob: ${j.probabilidade}%\n\n`;
    });
    
    navigator.clipboard.writeText(texto).then(() => {
      this.copySuccess = true;
      setTimeout(() => this.copySuccess = false, 2500);
    }).catch(err => {
      console.error('Falha ao copiar', err);
    });
  }

  gerarBilhete() {
    if(this.isGenerating) return;
    
    if(!this.currentUser || this.currentUser.trim() === '') {
      this.showLoginModal = true;
      return;
    }
    
    this.executarGeracao();
  }

  private executarGeracao() {
    this.isGenerating = true;

    const watchdog = setTimeout(() => {
      this.isGenerating = false;
    }, 15000);

    const valorEnviado = Math.round(this.valorApostaPadrao * 100) / 100;
    this.apiService.gerarBilhete(valorEnviado, 5, this.perfilRisco, this.currentUser)
      .pipe(finalize(() => {
        clearTimeout(watchdog);
        this.isGenerating = false;
        this.cdr.detectChanges();
      }))
      .subscribe({
        next: () => {
          this.carregarDados();
        },
        error: (err) => {
          console.error("Erro ao gerar bilhete:", err);
          const errorMsg = err.error?.detail || "Falha no servidor ao processar as cotações.";
          alert(errorMsg);
        }
      });
  }

  marcarStatus(id: number, status: string) {
    if (!this.currentUser) return;
    this.apiService.atualizarStatus(id, status, this.currentUser).subscribe({
      next: () => {
        this.carregarDados();
      },
      error: (err) => {
        console.error("Erro ao atualizar status:", err);
        alert(err.error?.detail || "Erro ao atualizar status.");
      }
    });
  }

  excluirBilhete(id: number) {
    if (!this.currentUser) return;
    if(confirm('Tem certeza que deseja excluir este bilhete permanentemente?')) {
      this.apiService.deletarBilhete(id, this.currentUser).subscribe({
        next: () => {
          this.carregarDados();
        },
        error: (err) => {
          console.error("Erro ao deletar bilhete:", err);
          alert(err.error?.detail || "Erro ao deletar bilhete.");
        }
      });
    }
  }

  zerarTudo() {
    if (!this.currentUser) return;
    if(confirm(`ATENÇÃO: Você está prestes a apagar TODOS os bilhetes de '${this.currentUser}' e resetar a banca. Continuar?`)) {
      this.apiService.zerarHistorico(this.currentUser).subscribe({
        next: () => {
          this.carregarDados();
        },
        error: (err) => {
          console.error("Erro ao zerar histórico:", err);
          alert(err.error?.detail || "Erro ao zerar histórico.");
        }
      });
    }
  }
}
