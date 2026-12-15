document.getElementById('yr').textContent=new Date().getFullYear();
(function(){
  var root=document.documentElement, btn=document.querySelector('.theme-toggle');
  function label(){btn.setAttribute('aria-label', root.getAttribute('data-theme')==='dark'?'Switch to light mode':'Switch to dark mode')}
  label();
  btn.addEventListener('click',function(){
    var t=root.getAttribute('data-theme')==='dark'?'light':'dark';
    root.setAttribute('data-theme',t); label();
    try{localStorage.setItem('theme',t)}catch(e){}
  });
  var mq=matchMedia('(prefers-color-scheme: dark)');
  mq.addEventListener&&mq.addEventListener('change',function(e){
    var s=null; try{s=localStorage.getItem('theme')}catch(err){}
    if(s!=='light'&&s!=='dark'){root.setAttribute('data-theme',e.matches?'dark':'light'); label();}
  });
})();
// contact form: opens a ready-to-send Gmail message (no server needed)
var enq=document.getElementById('enquiry'); if(enq) enq.addEventListener('submit',function(e){
  e.preventDefault();
  var f=e.target, name=f.name.value.trim(), email=f.email.value.trim(), msg=f.message.value.trim();
  var hp=f.website?f.website.value:'';
  var btn=f.querySelector('button[type=submit]'), note=document.getElementById('enquiry-note');
  function say(t,ok){ if(note){ note.textContent=t; note.className='form-note full '+(ok?'ok':'err'); } }
  function viaGmail(){
    var body='Name: '+name+'\nEmail: '+email+'\n\n'+msg;
    window.open('https://mail.google.com/mail/?view=cm&fs=1&to=dataversezm@gmail.com&su='+encodeURIComponent('Website enquiry from '+name)+'&body='+encodeURIComponent(body),'_blank','noopener');
  }
  if(btn) btn.disabled=true;
  fetch('/api/enquiry',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({name:name,email:email,message:msg,website:hp,service:'data science consulting'})})
  .then(function(r){
    if(r.ok){ f.reset(); say('Thanks '+name.split(' ')[0]+', we got your message and will reply soon.',true); }
    else { return r.json().then(function(d){ say((d&&d.error)||'Something went wrong. Please email us instead.',false); }); }
  })
  .catch(function(){ say('We could not send that just now, so we opened an email to us instead.',false); viaGmail(); })
  .then(function(){ if(btn) btn.disabled=false; });
});

