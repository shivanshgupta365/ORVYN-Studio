import * as Dialog from '@radix-ui/react-dialog';

export default function LargePreview({src,title,label='Larger preview'}:{src:string;title:string;label?:string}) {
  return <Dialog.Root><Dialog.Trigger className="large-preview-trigger" onClick={event=>{
    event.currentTarget.closest('.preview,.film-review')?.querySelector('video')?.pause();
  }}>{label}</Dialog.Trigger><Dialog.Portal>
    <Dialog.Overlay className="modal-overlay"/>
    <Dialog.Content className="large-preview-dialog">
      <div className="large-preview-heading"><Dialog.Title>{title}</Dialog.Title>
        <Dialog.Close className="secondary">Close preview</Dialog.Close></div>
      <Dialog.Description>Review movement, continuity and sound. Press Escape to return to your project.</Dialog.Description>
      <video src={src} controls autoPlay playsInline aria-label={title+' large preview'}/>
    </Dialog.Content>
  </Dialog.Portal></Dialog.Root>;
}
