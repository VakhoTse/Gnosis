import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';

interface NavItem {
  id: string;
  label: string;
  route: string;
}

@Component({
  selector: 'app-aside',
  imports: [RouterLink, RouterLinkActive],
  templateUrl: './aside.html',
  styleUrl: './aside.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Aside {
  protected readonly items: readonly NavItem[] = [
    { id: 'chat', label: 'Chat', route: '/chat' },
    { id: 'brain', label: 'Brain', route: '/brain' },
    { id: 'nerves', label: 'Nerves', route: '/nerves' },
    { id: 'memories', label: 'Memories', route: '/memories' },
    { id: 'providers', label: 'Providers', route: '/providers' },
    { id: 'usage', label: 'Usage', route: '/usage' },
    { id: 'privacy', label: 'Privacy', route: '/privacy' },
    { id: 'settings', label: 'Settings', route: '/settings' },
  ];
}
