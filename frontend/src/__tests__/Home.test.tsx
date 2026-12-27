import '@testing-library/jest-dom';
import { act, render, fireEvent, waitFor } from '@testing-library/react';
import { screen } from '@testing-library/dom';
import Home from '../../pages/index';
import ThemeProvider from '../../components/ThemeProvider';
import { LanguageProvider } from '../../contexts/LanguageContext';
import { useAuthStore } from '../../stores/authStore';

Element.prototype.scrollIntoView = jest.fn();

jest.mock('next/router', () => ({
  useRouter: () => ({ pathname: '/', query: {}, push: jest.fn() }),
}));

jest.mock('../../components/ChatInterface', () => () => <div>ChatInterface</div>);
jest.mock('../../components/AeonInterface', () => () => <div>AeonInterface</div>);
jest.mock('../../components/EvolutionDashboard', () => () => <div>EvolutionDashboard</div>);
jest.mock('../../components/MemoryView', () => () => <div>MemoryView</div>);
jest.mock('../../components/WebScanner', () => () => <div>WebScanner</div>);
jest.mock('../../components/FileUploader', () => () => <div>FileUploader</div>);
jest.mock('../../components/CognitiveBirthScreen', () => (props: any) => (
  <button onClick={() => props.onEnter({ category: 'Continue', snapshotName: '' })}>
    Enter
  </button>
));

const renderHome = () =>
  render(
    <ThemeProvider>
      <LanguageProvider>
        <Home />
      </LanguageProvider>
    </ThemeProvider>
  );

const enterApp = async () => {
  useAuthStore.setState({ user: { username: 'tester', role: 'poweruser' }, token: 'tok' });
  renderHome();
  fireEvent.click(screen.getByText('AEON'));
  const enter = await waitFor(() => screen.getByText('Enter'));
  fireEvent.click(enter);
  await waitFor(() => expect(screen.getByText('Chat')).toBeInTheDocument());
};

describe('Home Page', () => {
  it('renders the header with AEON title', async () => {
    await enterApp();
    expect(screen.getByText('AEON')).toBeInTheDocument();
  });

  it('renders all navigation tabs', async () => {
    await enterApp();
    expect(screen.getByText('Chat')).toBeInTheDocument();
    expect(screen.getByText('File')).toBeInTheDocument();
    expect(screen.getByText('Scansione web')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Conoscenza'));
    expect(screen.getByText('Memoria')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Sistema'));
    expect(screen.getByText('Evoluzione (AEML)')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Aiuto'));
    expect(screen.getByText('Guida')).toBeInTheDocument();
  });

  it('explains a refused request and clears the notice on navigation', async () => {
    await enterApp();
    expect(screen.queryByText(/richiede il ruolo poweruser/)).toBeNull();
    act(() => { window.dispatchEvent(new Event('aeon:forbidden')); });
    expect(screen.getByText(/richiede il ruolo poweruser/)).toBeInTheDocument();
    fireEvent.click(screen.getByText('File'));
    await waitFor(() => expect(screen.queryByText(/richiede il ruolo poweruser/)).toBeNull());
  });

  it('renders the footer', async () => {
    await enterApp();
    expect(screen.getByText('AEON v1.0.0')).toBeInTheDocument();
  });
});
